"""
Thermal sensor adapters for Phase 2 hardware telemetry integration.

Design goals:
- Keep ThermalEngine source-agnostic
- Prefer real hardware sensors when available
- Graceful fallback to synthetic estimation
- Thread-safe caching to avoid expensive polling each cycle
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from threading import Lock, local
from typing import Optional, Tuple

from utils.logger import get_logger

logger = get_logger("thermal.adapters")


class BaseThermalAdapter(ABC):
    @abstractmethod
    def is_available(self) -> bool:
        ...

    @abstractmethod
    def get_cpu_temp(self) -> Optional[float]:
        ...

    @abstractmethod
    def get_gpu_temp(self) -> Optional[float]:
        ...


class SyntheticAdapter(BaseThermalAdapter):
    _MIN_TEMP = 40.0
    _MAX_TEMP = 95.0

    def __init__(self) -> None:
        self._last_cpu_usage: float = 0.0

    def is_available(self) -> bool:
        return True

    @staticmethod
    def _clamp(value: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, value))

    def set_cpu_usage(self, cpu_usage: float) -> None:
        self._last_cpu_usage = self._clamp(float(cpu_usage), 0.0, 100.0)

    def get_cpu_temp(self) -> Optional[float]:
        estimated = 40.0 + (self._last_cpu_usage * 0.5)
        return round(self._clamp(estimated, self._MIN_TEMP, self._MAX_TEMP), 2)

    def get_gpu_temp(self) -> Optional[float]:
        return None


class LHMAdapter(BaseThermalAdapter):
    """Reads LibreHardwareMonitor through WMI, if the user has it running."""

    _RETRY_SECONDS = 60.0

    def __init__(self) -> None:
        self._thread_state = local()
        self._retry_at = 0.0

    def _client(self):
        # COM objects belong to the thread that created them, so keep one per thread.
        client = getattr(self._thread_state, "client", None)
        if client is None and time.monotonic() >= self._retry_at:
            try:
                import pythoncom  # type: ignore
                import wmi  # type: ignore

                pythoncom.CoInitialize()
                client = wmi.WMI(namespace=r"root\LibreHardwareMonitor")
                self._thread_state.client = client
            except Exception:
                self._retry_at = time.monotonic() + self._RETRY_SECONDS
        return client

    def is_available(self) -> bool:
        return self._client() is not None

    def _query_temperature_sensors(self):
        client = self._client()
        if client is None:
            return []
        try:
            return client.Sensor()
        except Exception:
            self._thread_state.client = None
            self._retry_at = time.monotonic() + self._RETRY_SECONDS
            return []

    def get_cpu_temp(self) -> Optional[float]:
        sensors = self._query_temperature_sensors()
        if not sensors:
            return None

        cpu_values = []
        for sensor in sensors:
            try:
                sensor_type = str(getattr(sensor, "SensorType", ""))
                name = str(getattr(sensor, "Name", ""))
                value = getattr(sensor, "Value", None)
                if sensor_type != "Temperature" or value is None:
                    continue
                name_upper = name.upper()
                if "CPU PACKAGE" in name_upper or "CPU CORE" in name_upper:
                    cpu_values.append(float(value))
            except Exception:
                continue

        if not cpu_values:
            return None
        return round(sum(cpu_values) / len(cpu_values), 2)

    def get_gpu_temp(self) -> Optional[float]:
        sensors = self._query_temperature_sensors()
        if not sensors:
            return None

        gpu_values = []
        for sensor in sensors:
            try:
                sensor_type = str(getattr(sensor, "SensorType", ""))
                name = str(getattr(sensor, "Name", ""))
                value = getattr(sensor, "Value", None)
                if sensor_type != "Temperature" or value is None:
                    continue
                if "GPU CORE" in name.upper():
                    gpu_values.append(float(value))
            except Exception:
                continue

        if not gpu_values:
            return None
        return round(sum(gpu_values) / len(gpu_values), 2)


class NvidiaAdapter(BaseThermalAdapter):
    def __init__(self) -> None:
        self._nvml = None
        self._available = False
        self._init_nvml()

    def _init_nvml(self) -> None:
        try:
            import pynvml  # type: ignore

            self._nvml = pynvml
            self._nvml.nvmlInit()
            self._available = True
        except Exception:
            self._nvml = None
            self._available = False

    def is_available(self) -> bool:
        return self._available

    def get_cpu_temp(self) -> Optional[float]:
        return None

    def get_gpu_temp(self) -> Optional[float]:
        if not self._available or self._nvml is None:
            return None
        try:
            handle = self._nvml.nvmlDeviceGetHandleByIndex(0)
            value = self._nvml.nvmlDeviceGetTemperature(
                handle, self._nvml.NVML_TEMPERATURE_GPU
            )
            return round(float(value), 2)
        except Exception:
            self._available = False
            return None


class ThermalAdapterManager:
    _instance: Optional["ThermalAdapterManager"] = None

    def __init__(self, cache_ttl_seconds: float = 1.5) -> None:
        self.adapters = [LHMAdapter(), NvidiaAdapter(), SyntheticAdapter()]
        self._cache_ttl = max(1.0, float(cache_ttl_seconds))
        self._cache_lock = Lock()
        self._cached_at = 0.0
        self._cached_value: Optional[Tuple[float, Optional[float], str, str]] = None
        self._last_source: Optional[str] = None

    @classmethod
    def get_instance(cls) -> "ThermalAdapterManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def get_best_temp(self, cpu_usage: float) -> Tuple[float, Optional[float], str, str]:
        now = time.time()
        with self._cache_lock:
            if self._cached_value and (now - self._cached_at) < self._cache_ttl:
                return self._cached_value

        cpu = max(0.0, min(100.0, float(cpu_usage)))
        best_cpu: Optional[float] = None
        best_gpu: Optional[float] = None
        best_source = "SyntheticAdapter"
        best_confidence = "low"

        # CPU and GPU readings can come from different sensors.
        for adapter in self.adapters:
            if isinstance(adapter, SyntheticAdapter):
                continue
            try:
                if not adapter.is_available():
                    continue
                if best_cpu is None:
                    best_cpu = adapter.get_cpu_temp()
                    if best_cpu is not None:
                        best_source = adapter.__class__.__name__
                        best_confidence = "high"
                if best_gpu is None:
                    best_gpu = adapter.get_gpu_temp()
            except Exception:
                continue

        if best_cpu is None:
            estimator = SyntheticAdapter()
            estimator.set_cpu_usage(cpu)
            best_cpu = estimator.get_cpu_temp() or 40.0

        result = (round(best_cpu, 2), best_gpu, best_source, best_confidence)

        with self._cache_lock:
            self._cached_value = result
            self._cached_at = now
            previous = self._last_source
            self._last_source = best_source

        if previous and previous != best_source:
            logger.info(
                'THERMAL_SOURCE_SWITCH {"event":"THERMAL_SOURCE_SWITCH","from":"%s","to":"%s"}',
                previous,
                best_source,
            )

        return result
