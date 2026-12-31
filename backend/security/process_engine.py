"""Process collection engine for Phase 3."""

from __future__ import annotations

import ntpath
import os

import psutil

from utils.process_sampler import sample_processes

from .sec_config import (
    CPU_SPIKE_THRESHOLD,
    FOREGROUND_APPS,
    IDLE_CPU_THRESHOLD,
    IDLE_RAM_THRESHOLD_MB,
    KNOWN_SAFE_PROCESSES,
    RAM_HOG_THRESHOLD_MB,
    UNSIGNED_BUILDS_EXPECTED,
    WINDOWS_ONLY_PROCESSES,
)
from .sec_models import ProcessInfo
from .signature import INVALID, UNSIGNED, VALID, get_signatures

MAX_PROCESSES = 40
_TRUSTED_NAMES = KNOWN_SAFE_PROCESSES | FOREGROUND_APPS | WINDOWS_ONLY_PROCESSES


def _rss_to_mb(rss_bytes: int) -> float:
    """Convert RSS bytes to MB."""
    return float(max(rss_bytes, 0)) / (1024 * 1024)


def _is_in_windows_folder(exe_path: str) -> bool:
    root = ntpath.normcase(ntpath.normpath(os.environ.get("SystemRoot", r"C:\Windows")))
    path = ntpath.normcase(ntpath.normpath(exe_path.removeprefix("\\\\?\\")))
    return path.startswith(root + "\\")


def _is_masquerading(name: str, proc: ProcessInfo) -> bool:
    """True if a process uses a trusted name but is not the program it claims to be."""
    if not proc.exe_path:
        return False
    if name in WINDOWS_ONLY_PROCESSES:
        return not _is_in_windows_folder(proc.exe_path)
    if name in KNOWN_SAFE_PROCESSES and name not in UNSIGNED_BUILDS_EXPECTED:
        return proc.signature in {UNSIGNED, INVALID}
    return False


def classify_process(proc: ProcessInfo) -> ProcessInfo:
    """Classify by name, file location and signature, and set idle/background flags."""
    name = (proc.name or "").lower()

    if _is_masquerading(name, proc):
        proc.classification = "masquerading"
    elif name in _TRUSTED_NAMES or proc.signature == VALID:
        proc.classification = "known_safe"
    elif proc.cpu_percent > CPU_SPIKE_THRESHOLD or proc.ram_mb > RAM_HOG_THRESHOLD_MB:
        proc.classification = "suspicious"
    else:
        proc.classification = "unknown"

    proc.is_background = name not in FOREGROUND_APPS
    proc.is_idle = proc.cpu_percent < IDLE_CPU_THRESHOLD and proc.ram_mb > IDLE_RAM_THRESHOLD_MB
    return proc


def _exe_path(pid: int) -> str:
    try:
        return psutil.Process(pid).exe() or ""
    except (psutil.Error, OSError):
        return ""


def get_processes() -> list[ProcessInfo]:
    """Return the busiest processes, plus any that impersonate a trusted program."""
    processes = [
        ProcessInfo(
            pid=sample.pid,
            name=sample.name,
            cpu_percent=sample.cpu_percent,
            ram_mb=_rss_to_mb(sample.rss_bytes),
            exe_path=_exe_path(sample.pid),
        )
        for sample in sample_processes()
        if sample.pid > 0
    ]
    processes.sort(key=lambda p: (p.cpu_percent, p.ram_mb), reverse=True)

    # Windows components are judged by location, so only the rest needs a signature check.
    to_verify = [
        proc.exe_path
        for index, proc in enumerate(processes)
        if (index < MAX_PROCESSES or proc.name.lower() in KNOWN_SAFE_PROCESSES)
        and proc.name.lower() not in WINDOWS_ONLY_PROCESSES
    ]
    signatures = get_signatures(to_verify)
    for proc in processes:
        proc.signature = signatures.get(proc.exe_path, "unknown")
        classify_process(proc)

    impostors = [proc for proc in processes if proc.classification == "masquerading"]
    others = [proc for proc in processes if proc.classification != "masquerading"]
    return (impostors + others)[:MAX_PROCESSES]


def analyze_processes() -> dict:
    """Compatibility wrapper for older pipeline calls."""
    items = get_processes()
    return {
        "processes": [
            {
                "pid": p.pid,
                "name": p.name,
                "cpu_percent": p.cpu_percent,
                "ram_mb": p.ram_mb,
                "exe_path": p.exe_path,
                "classification": p.classification,
                "signature": p.signature,
                "is_background": p.is_background,
                "is_idle": p.is_idle,
            }
            for p in items
        ]
    }
