from __future__ import annotations

import time
import os
import ctypes
from collections import Counter
from typing import Dict, List, Optional

import psutil

from utils.process_sampler import ProcessSample, sample_processes

from .constants import CRITICAL_PROCESSES
from .models import ProcessInfo, SystemSnapshot


_BYTES_PER_MB = 1024.0 * 1024.0


def _bytes_to_mb(value: int) -> float:
	return float(value) / _BYTES_PER_MB


def _safe_username(pid: int) -> Optional[str]:
	try:
		return psutil.Process(pid).username()
	except (psutil.Error, OSError):
		return None


def _count_connections() -> Dict[int, int]:
	"""Open inet connections per PID, from one system-wide query."""
	try:
		connections = psutil.net_connections(kind="inet")
	except (psutil.Error, OSError):
		return {}
	return Counter(connection.pid for connection in connections if connection.pid)


def _get_active_window_title() -> Optional[str]:
	try:
		if os.name == 'nt':
			hwnd = ctypes.windll.user32.GetForegroundWindow()
			if hwnd:
				length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
				buf = ctypes.create_unicode_buffer(length + 1)
				ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
				return buf.value if buf.value else None
	except Exception:
		pass
	return None


def _collect_services() -> List[Dict[str, str]]:
	services: List[Dict[str, str]] = []
	if not hasattr(psutil, "win_service_iter"):
		return services

	try:
		for service in psutil.win_service_iter():
			try:
				services.append(
					{
						"name": service.name(),
						"status": service.status(),
						"display_name": service.display_name(),
					}
				)
			except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
				continue
	except (psutil.AccessDenied, NotImplementedError, OSError, AttributeError):
		return []

	return services


def _collect_gpu_metrics() -> tuple[float, float, List[Dict[str, object]]]:
	gpu_percent = 0.0
	gpu_memory_percent = 0.0
	gpu_heavy_processes: List[Dict[str, object]] = []

	try:
		import pynvml  # type: ignore

		pynvml.nvmlInit()
		try:
			handle = pynvml.nvmlDeviceGetHandleByIndex(0)
			util = pynvml.nvmlDeviceGetUtilizationRates(handle)
			memory = pynvml.nvmlDeviceGetMemoryInfo(handle)

			gpu_percent = float(getattr(util, "gpu", 0.0) or 0.0)
			total = float(getattr(memory, "total", 0.0) or 0.0)
			used = float(getattr(memory, "used", 0.0) or 0.0)
			gpu_memory_percent = (used / total) * 100.0 if total > 0.0 else 0.0

			pid_to_gpu_bytes: Dict[int, int] = {}
			for getter_name in (
				"nvmlDeviceGetComputeRunningProcesses",
				"nvmlDeviceGetGraphicsRunningProcesses",
			):
				getter = getattr(pynvml, getter_name, None)
				if getter is None:
					continue
				try:
					running_processes = getter(handle) or []
				except Exception:
					continue

				for gpu_proc in running_processes:
					try:
						pid = int(getattr(gpu_proc, "pid", 0) or 0)
						used_bytes = int(getattr(gpu_proc, "usedGpuMemory", 0) or 0)
					except (TypeError, ValueError):
						continue

					if pid <= 0:
						continue

					if used_bytes < 0 or used_bytes > (1 << 60):
						used_bytes = 0

					pid_to_gpu_bytes[pid] = pid_to_gpu_bytes.get(pid, 0) + used_bytes

			for pid, used_bytes in sorted(
				pid_to_gpu_bytes.items(), key=lambda item: item[1], reverse=True
			)[:5]:
				try:
					process_name = psutil.Process(pid).name() or "unknown"
				except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
					process_name = "unknown"

				gpu_heavy_processes.append(
					{
						"pid": pid,
						"name": process_name,
						"gpu_memory_mb": round(float(used_bytes) / _BYTES_PER_MB, 2),
					}
				)
		finally:
			try:
				pynvml.nvmlShutdown()
			except Exception:
				pass
	except Exception:
		gpu_percent = 0.0
		gpu_memory_percent = 0.0
		gpu_heavy_processes = []

	return gpu_percent, gpu_memory_percent, gpu_heavy_processes


def _system_drive() -> str:
	"""The Windows drive. "/" would mean whichever drive JOC was started from."""
	if os.name == "nt":
		return os.environ.get("SystemDrive", "C:") + "\\"
	return "/"


def _usage_by_app(samples: List[ProcessSample], field: str, scale: float = 1.0, limit: int = 4) -> List[Dict[str, object]]:
	"""The apps using the most of something. A browser is one app, not thirty processes."""
	apps: Dict[str, Dict[str, object]] = {}
	for sample in samples:
		if sample.name.lower().replace(".exe", "") in CRITICAL_PROCESSES:
			continue
		app = apps.setdefault(sample.name, {"name": sample.name, "processes": 0, field: 0.0})
		app["processes"] += 1
		app[field] += (getattr(sample, field) or 0.0) * scale
	ranked = sorted(apps.values(), key=lambda app: app[field], reverse=True)[:limit]
	return [{**app, field: round(app[field], 1)} for app in ranked]


class SnapshotCollector:
	def __init__(self):
		self._previous_disk = None
		self._previous_net = None
		self._previous_time = None

	def collect(self) -> SystemSnapshot:

		samples = sample_processes()
		connections_by_pid = _count_connections()

		cpu_percent = psutil.cpu_percent(interval=0.1)
		cpu_per_core = psutil.cpu_percent(interval=None, percpu=True)

		vm = psutil.virtual_memory()
		disk_usage = psutil.disk_usage(_system_drive())
		services = _collect_services()
		gpu_percent, gpu_memory_percent, gpu_heavy_processes = _collect_gpu_metrics()
		if os.getenv("JOC_DEBUG_GPU", "false").lower() == "true":
			print(f"[GPU] {gpu_percent:.1f}% | VRAM {gpu_memory_percent:.1f}%")

		def to_process_info(sample: ProcessSample) -> ProcessInfo:
			return ProcessInfo(
				pid=sample.pid,
				name=sample.name,
				cpu_percent=sample.cpu_percent,
				memory_mb=_bytes_to_mb(sample.rss_bytes),
				memory_percent=sample.memory_percent,
				status=sample.status,
				create_time=sample.create_time,
				num_threads=sample.num_threads,
				io_read_bytes=sample.read_bytes,
				io_write_bytes=sample.write_bytes,
				username=_safe_username(sample.pid),
				net_connections=connections_by_pid.get(sample.pid, 0),
			)

		heaviest = {
			sample.pid: sample
			for ranking in (
				sorted(samples, key=lambda item: item.rss_bytes, reverse=True)[:5],
				sorted(samples, key=lambda item: item.cpu_percent, reverse=True)[:5],
			)
			for sample in ranking
		}
		top_processes = [to_process_info(sample) for sample in heaviest.values()]
		disk_heavy_processes = [
			to_process_info(sample)
			for sample in sorted(samples, key=lambda item: item.read_bytes + item.write_bytes, reverse=True)[:5]
		]

		if os.getenv("JOC_DEBUG_DISK", "false").lower() == "true" and disk_heavy_processes:
			top_entry = disk_heavy_processes[0]
			print(f"[DISK] Top process: {top_entry.name} ({_bytes_to_mb(top_entry.io_read_bytes):.1f}MB read)")

		network_heavy_processes = [
			{
				"pid": sample.pid,
				"name": sample.name,
				"connections": connections_by_pid.get(sample.pid, 0),
			}
			for sample in sorted(samples, key=lambda item: connections_by_pid.get(item.pid, 0), reverse=True)[:5]
		]

		if os.getenv("JOC_DEBUG_NET", "false").lower() == "true" and network_heavy_processes:
			top_net = network_heavy_processes[0]
			print(f"[NET] {top_net['name']} -> {top_net['connections']} connections")

		current_time = time.time()
		disk_counters = psutil.disk_io_counters()
		net_counters = psutil.net_io_counters()
		current_disk = None
		current_net = None

		if disk_counters is not None:
			current_disk = (float(disk_counters.read_bytes), float(disk_counters.write_bytes))
		if net_counters is not None:
			current_net = (float(net_counters.bytes_sent), float(net_counters.bytes_recv))

		disk_read_rate = 0.0
		disk_write_rate = 0.0
		net_sent_rate = 0.0
		net_recv_rate = 0.0

		if self._previous_time is not None:
			time_diff = current_time - self._previous_time
			if time_diff <= 0:
				disk_read_rate = 0.0
				disk_write_rate = 0.0
				net_sent_rate = 0.0
				net_recv_rate = 0.0
			else:
				if self._previous_disk is not None and current_disk is not None:
					prev_read, prev_write = self._previous_disk
					curr_read, curr_write = current_disk
					disk_read_delta = max(0.0, curr_read - prev_read)
					disk_write_delta = max(0.0, curr_write - prev_write)
					disk_read_rate = disk_read_delta / time_diff
					disk_write_rate = disk_write_delta / time_diff
				if self._previous_net is not None and current_net is not None:
					prev_sent, prev_recv = self._previous_net
					curr_sent, curr_recv = current_net
					net_sent_delta = max(0.0, curr_sent - prev_sent)
					net_recv_delta = max(0.0, curr_recv - prev_recv)
					net_sent_rate = net_sent_delta / time_diff
					net_recv_rate = net_recv_delta / time_diff

		self._previous_disk = current_disk
		self._previous_net = current_net
		self._previous_time = current_time

		return SystemSnapshot(
			timestamp=current_time,
			cpu_percent=cpu_percent,
			cpu_per_core=cpu_per_core,
			memory_total_mb=_bytes_to_mb(vm.total),
			memory_used_mb=_bytes_to_mb(vm.used),
			memory_percent=vm.percent,
			swap_percent=psutil.swap_memory().percent,
			disk_total=int(disk_usage.total),
			disk_used=int(disk_usage.used),
			disk_percent=float(disk_usage.percent),
			disk_read_bytes_per_sec=disk_read_rate,
			disk_write_bytes_per_sec=disk_write_rate,
			net_bytes_sent_per_sec=net_sent_rate,
			net_bytes_recv_per_sec=net_recv_rate,
			process_count=len(samples),
			top_processes=top_processes,
			top_memory_apps=_usage_by_app(samples, "memory_percent"),
			top_cpu_apps=_usage_by_app(samples, "cpu_percent", scale=1 / (psutil.cpu_count() or 1)),
			disk_heavy_processes=disk_heavy_processes,
			boot_time=psutil.boot_time(),
			active_window=_get_active_window_title(),
			services=services,
			gpu_percent=gpu_percent,
			gpu_memory_percent=gpu_memory_percent,
			gpu_heavy_processes=gpu_heavy_processes,
			network_heavy_processes=network_heavy_processes,
		)

_default_collector = SnapshotCollector()

def collect_snapshot() -> SystemSnapshot:
	return _default_collector.collect()
