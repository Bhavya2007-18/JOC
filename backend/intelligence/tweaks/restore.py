"""What tweaks change, and how to put it back exactly as it was."""

from __future__ import annotations

import ctypes
import re
import subprocess
from typing import Dict, Iterable, List, Optional, Tuple

import psutil

from .context import ExecutionContext

BALANCED_GUID = "381b4222-f694-41f0-9685-ff5bb260df2e"
_GUID_PATTERN = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")

# Windows priority classes from lowest to highest (their numeric values are not ordered).
_PRIORITY_ORDER = [
    getattr(psutil, name)
    for name in (
        "IDLE_PRIORITY_CLASS",
        "BELOW_NORMAL_PRIORITY_CLASS",
        "NORMAL_PRIORITY_CLASS",
        "ABOVE_NORMAL_PRIORITY_CLASS",
        "HIGH_PRIORITY_CLASS",
        "REALTIME_PRIORITY_CLASS",
    )
    if hasattr(psutil, name)
]


def get_foreground_pid() -> Optional[int]:
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) if pid.value else None
    except Exception:
        return None


def get_active_power_guid() -> str:
    try:
        result = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=5)
        match = _GUID_PATTERN.search(result.stdout or "")
        if result.returncode == 0 and match:
            return match.group(0)
    except (OSError, subprocess.SubprocessError):
        pass
    return BALANCED_GUID


def set_power_plan(guid: str) -> bool:
    try:
        return subprocess.run(["powercfg", "/setactive", guid], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def set_priority(proc: psutil.Process, priority: int, snapshot: Dict[str, dict]) -> None:
    """Change a process priority, remembering the original in ``snapshot``."""
    original = {"nice": int(proc.nice()), "create_time": proc.create_time()}
    proc.nice(priority)
    snapshot.setdefault(str(proc.pid), original)


def lower_priority(proc: psutil.Process, priority: int, snapshot: Dict[str, dict]) -> bool:
    """Like set_priority, but never raises a process that already runs lower."""
    current = proc.nice()
    if current in _PRIORITY_ORDER and priority in _PRIORITY_ORDER:
        if _PRIORITY_ORDER.index(current) <= _PRIORITY_ORDER.index(priority):
            return False
    set_priority(proc, priority, snapshot)
    return True


def restore_priorities(snapshot: object) -> Tuple[int, List[dict]]:
    """Return (restored count, failures). Processes that have exited are skipped."""
    restored = 0
    failed: List[dict] = []
    if not isinstance(snapshot, dict):
        return restored, failed

    for pid_text, entry in snapshot.items():
        # Records from older versions hold just the priority number.
        saved = entry if isinstance(entry, dict) else {"nice": entry}
        try:
            proc = psutil.Process(int(pid_text))
            created = saved.get("create_time")
            if created is not None and abs(proc.create_time() - float(created)) > 1.0:
                continue  # Windows reused the PID for a different process.
            proc.nice(int(saved["nice"]))
            restored += 1
        except psutil.NoSuchProcess:
            continue
        except (psutil.Error, OSError, KeyError, TypeError, ValueError) as exc:
            failed.append({"pid": pid_text, "error": str(exc)})
    return restored, failed


def raw_effects(context: Optional[ExecutionContext]) -> Dict[str, object]:
    """Effects recorded when the tweak being reverted was applied."""
    snapshot = getattr(context, "snapshot", None)
    original = snapshot.get("original_result") if isinstance(snapshot, dict) else None
    effects = original.get("effects") if isinstance(original, dict) else None
    if not isinstance(effects, dict):
        return {}
    raw = effects.get("raw")
    return raw if isinstance(raw, dict) else effects


def names(processes: Iterable[object]) -> List[str]:
    return sorted({str(item["name"]) for item in processes if isinstance(item, dict) and item.get("name")})
