from __future__ import annotations

import hashlib
import threading
import time
from typing import Any, Dict, List

import psutil

from utils.logger import get_logger

from .base_simulation import BaseSimulation


logger = get_logger("validation.red.cpu_spike")


class CpuSpikeSimulation(BaseSimulation):
    """Holds the processor near ``target_percent`` for ``duration`` seconds."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._stop_event = threading.Event()
        self._threads: List[threading.Thread] = []
        self._before = 0.0  # how busy the PC was without the test
        self._active = 0  # how many threads may work right now

    def setup(self) -> None:
        self._before = busy = psutil.cpu_percent(interval=0.5)
        if busy >= self.safety_guard.config.cpu_ceiling_percent:
            raise RuntimeError(f"CPU safety ceiling exceeded: already at {busy:.0f}%")

    def _worker(self, index: int) -> None:
        block = bytes(4 * 1024 * 1024)
        while not self._stop_event.is_set():
            if index < self._active:
                hashlib.sha256(block)  # lets other threads run, so every core can work
            else:
                self._stop_event.wait(0.05)

    def execute(self) -> Dict[str, Any]:
        duration = min(30.0, max(1.0, float(self.parameters.get("duration", 10))))
        target = min(85.0, max(10.0, float(self.parameters.get("target_percent", 80))))
        result = {"simulation": "cpu_spike", "dry_run": self.dry_run, "duration": duration, "target_percent": target}
        if self.dry_run:
            return result

        cores = psutil.cpu_count() or 4
        for index in range(cores):
            thread = threading.Thread(target=self._worker, args=(index,), daemon=True)
            self._threads.append(thread)
            thread.start()

        peak = 0.0
        start = time.time()
        while time.time() - start < duration:
            self.safety_guard.raise_if_abort_requested()
            used = psutil.cpu_percent(interval=0.3)
            peak = max(peak, used)
            # Fill what is free up to the target and give way when other apps need it.
            step = round((target - used) / 100 * cores * 0.5)  # half a step, so it does not overshoot
            self._active = max(0, min(cores, self._active + step))
        return {**result, "before_cpu_percent": self._before, "peak_cpu_percent": peak}

    def cleanup(self) -> None:
        self._stop_event.set()
        for thread in self._threads:
            thread.join(timeout=1.0)
        logger.info("CPU spike simulation cleaned up id=%s", self.simulation_id)

    def metadata(self) -> Dict[str, Any]:
        return {
            "type": "cpu_spike",
            "simulation_id": self.simulation_id,
            "correlation_id": self.correlation_id,
            "parameters": self.parameters,
        }

