"""One fast, shared view of every running process.

Reading CPU, memory, I/O, threads and status through psutil opens each process
several times, which takes many seconds with a few hundred processes. Windows can
return all of it in a single ``NtQuerySystemInformation`` call (milliseconds, no
admin rights needed), so every part of JOC that needs a process list uses this.

``cpu_percent`` follows psutil: 100 means one fully used core.
"""

from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import psutil

_SYSTEM_PROCESS_INFORMATION_CLASS = 5
_STATUS_INFO_LENGTH_MISMATCH = 0xC0000004
_FILETIME_UNIX_EPOCH = 116444736000000000
_TICKS_PER_SECOND = 10_000_000  # 100 ns units
_THREAD_STATE_WAITING = 5
_WAIT_REASON_SUSPENDED = 5
# The kernel's display name -> the name psutil reports and JOC's lists use.
_KERNEL_NAMES = {"Memory Compression": "MemCompression"}
_FIRST_SAMPLE_WINDOW_SECONDS = 0.15


@dataclass(frozen=True)
class ProcessSample:
    pid: int
    name: str
    create_time: float
    cpu_percent: float
    rss_bytes: int
    memory_percent: float
    read_bytes: int
    write_bytes: int
    num_threads: int
    status: str


@dataclass(frozen=True)
class _RawProcess:
    pid: int
    name: str
    create_time: float
    cpu_seconds: float
    rss_bytes: int
    read_bytes: int
    write_bytes: int
    num_threads: int
    status: str


class _UnicodeString(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


class _SystemProcessInformation(ctypes.Structure):
    _fields_ = [
        ("NextEntryOffset", wintypes.ULONG),
        ("NumberOfThreads", wintypes.ULONG),
        ("WorkingSetPrivateSize", ctypes.c_longlong),
        ("HardFaultCount", wintypes.ULONG),
        ("NumberOfThreadsHighWatermark", wintypes.ULONG),
        ("CycleTime", ctypes.c_ulonglong),
        ("CreateTime", ctypes.c_longlong),
        ("UserTime", ctypes.c_longlong),
        ("KernelTime", ctypes.c_longlong),
        ("ImageName", _UnicodeString),
        ("BasePriority", wintypes.LONG),
        ("UniqueProcessId", ctypes.c_void_p),
        ("InheritedFromUniqueProcessId", ctypes.c_void_p),
        ("HandleCount", wintypes.ULONG),
        ("SessionId", wintypes.ULONG),
        ("UniqueProcessKey", ctypes.c_void_p),
        ("PeakVirtualSize", ctypes.c_size_t),
        ("VirtualSize", ctypes.c_size_t),
        ("PageFaultCount", wintypes.ULONG),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivatePageCount", ctypes.c_size_t),
        ("ReadOperationCount", ctypes.c_longlong),
        ("WriteOperationCount", ctypes.c_longlong),
        ("OtherOperationCount", ctypes.c_longlong),
        ("ReadTransferCount", ctypes.c_longlong),
        ("WriteTransferCount", ctypes.c_longlong),
        ("OtherTransferCount", ctypes.c_longlong),
    ]


class _SystemThreadInformation(ctypes.Structure):
    _fields_ = [
        ("KernelTime", ctypes.c_longlong),
        ("UserTime", ctypes.c_longlong),
        ("CreateTime", ctypes.c_longlong),
        ("WaitTime", wintypes.ULONG),
        ("StartAddress", ctypes.c_void_p),
        ("ProcessId", ctypes.c_void_p),
        ("ThreadId", ctypes.c_void_p),
        ("Priority", wintypes.LONG),
        ("BasePriority", wintypes.LONG),
        ("ContextSwitches", wintypes.ULONG),
        ("ThreadState", wintypes.ULONG),
        ("WaitReason", wintypes.ULONG),
    ]


def _query_process_buffer():
    query = ctypes.windll.ntdll.NtQuerySystemInformation
    query.restype = ctypes.c_ulong
    size = 1 << 20
    while True:
        buffer = ctypes.create_string_buffer(size)
        needed = wintypes.ULONG(0)
        status = query(_SYSTEM_PROCESS_INFORMATION_CLASS, buffer, size, ctypes.byref(needed))
        if status == 0:
            return buffer
        if status != _STATUS_INFO_LENGTH_MISMATCH:
            raise OSError(f"NtQuerySystemInformation failed: 0x{status:08X}")
        size = max(size * 2, needed.value + (1 << 16))


def _is_suspended(address: int, thread_count: int) -> bool:
    if thread_count == 0:
        return False
    threads = (_SystemThreadInformation * thread_count).from_address(address)
    return all(
        thread.ThreadState == _THREAD_STATE_WAITING and thread.WaitReason == _WAIT_REASON_SUSPENDED
        for thread in threads
    )


def _read_windows() -> List[_RawProcess]:
    buffer = _query_process_buffer()
    base = ctypes.addressof(buffer)
    header_size = ctypes.sizeof(_SystemProcessInformation)
    processes: List[_RawProcess] = []
    offset = 0

    while True:
        entry = _SystemProcessInformation.from_address(base + offset)
        pid = int(entry.UniqueProcessId or 0)
        image = entry.ImageName
        name = ctypes.wstring_at(image.Buffer, image.Length // 2) if image.Buffer else ""
        name = _KERNEL_NAMES.get(name, name)
        suspended = _is_suspended(base + offset + header_size, entry.NumberOfThreads)
        processes.append(
            _RawProcess(
                pid=pid,
                name=name or ("System Idle Process" if pid == 0 else "unknown"),
                create_time=max(0.0, (entry.CreateTime - _FILETIME_UNIX_EPOCH) / _TICKS_PER_SECOND),
                cpu_seconds=(entry.UserTime + entry.KernelTime) / _TICKS_PER_SECOND,
                rss_bytes=int(entry.WorkingSetSize),
                read_bytes=int(entry.ReadTransferCount),
                write_bytes=int(entry.WriteTransferCount),
                num_threads=int(entry.NumberOfThreads),
                status=psutil.STATUS_STOPPED if suspended else psutil.STATUS_RUNNING,
            )
        )
        if entry.NextEntryOffset == 0:
            return processes
        offset += entry.NextEntryOffset


def _read_psutil() -> List[_RawProcess]:
    """Portable fallback, much slower on Windows."""
    processes: List[_RawProcess] = []
    for proc in psutil.process_iter():
        try:
            with proc.oneshot():
                times = proc.cpu_times()
                try:
                    io = proc.io_counters()
                    read_bytes, write_bytes = io.read_bytes, io.write_bytes
                except (psutil.AccessDenied, AttributeError):
                    read_bytes = write_bytes = 0
                processes.append(
                    _RawProcess(
                        pid=proc.pid,
                        name=proc.name() or "unknown",
                        create_time=proc.create_time(),
                        cpu_seconds=times.user + times.system,
                        rss_bytes=proc.memory_info().rss,
                        read_bytes=read_bytes,
                        write_bytes=write_bytes,
                        num_threads=proc.num_threads(),
                        status=proc.status(),
                    )
                )
        except psutil.Error:
            continue
    return processes


def _read_processes() -> List[_RawProcess]:
    if os.name == "nt":
        try:
            return _read_windows()
        except OSError:
            pass
    return _read_psutil()


class ProcessSampler:
    """Thread-safe sampler; callers within ``max_age`` seconds share one reading."""

    def __init__(self, reader=_read_processes) -> None:
        self._reader = reader
        self._lock = threading.Lock()
        self._previous: Optional[Dict[Tuple[int, float], float]] = None
        self._previous_time = 0.0
        self._samples: List[ProcessSample] = []

    def sample(self, max_age: float = 1.0) -> List[ProcessSample]:
        with self._lock:
            if self._samples and time.monotonic() - self._previous_time <= max_age:
                return list(self._samples)

            if self._previous is None:
                # CPU usage needs two readings; take the first one now.
                self._remember(self._reader(), time.monotonic())
                time.sleep(_FIRST_SAMPLE_WINDOW_SECONDS)

            raw = self._reader()
            now = time.monotonic()
            elapsed = max(now - self._previous_time, 1e-6)
            total_memory = psutil.virtual_memory().total or 1
            previous = self._previous or {}
            self._samples = [
                ProcessSample(
                    pid=item.pid,
                    name=item.name,
                    create_time=item.create_time,
                    cpu_percent=self._cpu_percent(item, previous, elapsed),
                    rss_bytes=item.rss_bytes,
                    memory_percent=item.rss_bytes / total_memory * 100.0,
                    read_bytes=item.read_bytes,
                    write_bytes=item.write_bytes,
                    num_threads=item.num_threads,
                    status=item.status,
                )
                for item in raw
            ]
            self._remember(raw, now)
            return list(self._samples)

    def _remember(self, raw: List[_RawProcess], now: float) -> None:
        self._previous = {(item.pid, item.create_time): item.cpu_seconds for item in raw}
        self._previous_time = now

    @staticmethod
    def _cpu_percent(item: _RawProcess, previous: Dict[Tuple[int, float], float], elapsed: float) -> float:
        before = previous.get((item.pid, item.create_time))
        # PID 0 accumulates idle time, which is the opposite of usage.
        if before is None or item.pid == 0:
            return 0.0
        return round(max(0.0, item.cpu_seconds - before) / elapsed * 100.0, 1)


_sampler = ProcessSampler()


def sample_processes(max_age: float = 1.0) -> List[ProcessSample]:
    """Every running process, at most ``max_age`` seconds old."""
    return _sampler.sample(max_age)
