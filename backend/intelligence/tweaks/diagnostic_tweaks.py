from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
from typing import Dict, List, Optional

import psutil

from services.optimizer.cleanup import run_cleanup
from utils.paths import get_persistent_path
from ..models import RiskLevel
from .base import SystemTweak
from .context import ExecutionContext
from .registry import register_tweak

_BALANCED_GUID = "381b4222-f694-41f0-9685-ff5bb260df2e"
_HIGH_PERF_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

_PROTECTED_STARTUP_TOKENS = {
    "securityhealth",
    "windowsdefender",
    "defender",
    "ctfmon",
    "joc",
}

_CRITICAL_WINDOWS_SERVICES = {
    "rpcss",
    "dcomlaunch",
    "lsm",
    "windefend",
    "mpssvc",
    "eventlog",
    "dhcp",
    "dnscache",
    "nsi",
    "plugplay",
    "power",
    "profsvc",
    "samss",
    "schedule",
    "systemeventsbroker",
    "themes",
    "audiosrv",
    "audioendpointbuilder",
    "bfe",
    "cryptsvc",
    "lanmanworkstation",
    "netman",
    "winmgmt",
    "wscsvc",
}

_OPTIONAL_CANDIDATE_SERVICES = [
    "DiagTrack",
    "MapsBroker",
    "lfsvc",
    "Fax",
    "WSearch",
    "SysMain",
    "XblAuthManager",
    "XboxNetApiSvc",
]

_CRITICAL_PROCS = {
    "explorer.exe",
    "winlogon.exe",
    "csrss.exe",
    "services.exe",
    "lsass.exe",
    "system",
    "svchost.exe",
    "system idle process",
    "registry",
    "smss.exe",
    "wininit.exe",
    "dwm.exe",
    "memcompression",
    "fontdrvhost.exe",
    "lsaiso.exe",
}


def _is_admin() -> bool:
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def _get_active_power_guid() -> str:
    try:
        res = subprocess.run(
            ["powercfg", "/getactivescheme"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout:
            match = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", res.stdout)
            if match:
                return match.group(1)
    except Exception:
        pass
    return _BALANCED_GUID


def _extract_raw_effects(context: Optional[ExecutionContext]) -> Dict[str, object]:
    snapshot = getattr(context, "snapshot", None) or {}
    if not isinstance(snapshot, dict):
        return {}
    original = snapshot.get("original_result", {})
    if not isinstance(original, dict):
        return {}
    effects = original.get("effects", {})
    if isinstance(effects, dict):
        raw = effects.get("raw")
        if isinstance(raw, dict):
            return raw
        return effects
    return {}


class HighPerformanceModeTweak(SystemTweak):
    """Switches Windows power plan to High Performance with revert to prior scheme."""

    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request()
        is_dry = context.simulated
        previous_guid = _get_active_power_guid()

        if is_dry:
            return {
                "status": "success",
                "summary": "Preview: Would switch Windows power scheme to High Performance.",
                "dry_run": True,
                "effects": {
                    "power_plan": "Preview: High Performance",
                    "previous_guid": previous_guid,
                    "details": [
                        f"Current active scheme GUID: {previous_guid}",
                        f"Target scheme GUID: {_HIGH_PERF_GUID} (High Performance)",
                    ],
                },
            }

        try:
            res = subprocess.run(
                ["powercfg", "/setactive", _HIGH_PERF_GUID],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode != 0:
                return {
                    "status": "failed",
                    "summary": "Failed to activate High Performance power plan.",
                    "message": res.stderr.strip() or "powercfg returned non-zero exit status",
                    "dry_run": False,
                    "effects": {"previous_guid": previous_guid, "details": []},
                }
            return {
                "status": "success",
                "summary": "High Performance power scheme activated.",
                "dry_run": False,
                "effects": {
                    "power_plan": "High Performance",
                    "previous_guid": previous_guid,
                    "details": [
                        f"Switched power plan from {previous_guid} to High Performance",
                        "Prior scheme stored for one-click revert",
                    ],
                },
            }
        except Exception as exc:
            return {"status": "failed", "message": str(exc), "dry_run": False, "effects": {}}

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        raw = _extract_raw_effects(context)
        restore_guid = str(raw.get("previous_guid") or _BALANCED_GUID)
        if not context.simulated:
            try:
                subprocess.run(["powercfg", "/setactive", restore_guid], capture_output=True, timeout=5)
            except Exception as exc:
                return {"status": "failed", "message": str(exc), "effects": {}}
        return {
            "status": "success",
            "summary": "Restored previous Windows power plan.",
            "message": f"Restored power scheme {restore_guid}",
            "effects": {"power_plan": restore_guid, "details": [f"Restored scheme GUID: {restore_guid}"]},
        }


class DiskCleanupTweak(SystemTweak):
    """Runs safe temporary and cache directory cleanup."""

    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request()
        res = run_cleanup(context=context)
        freed_mb = round(float(res.get("total_bytes_freed", 0)) / (1024 * 1024), 2)
        details = [
            f"{'Preview' if context.simulated else 'Cleaned'} {item['path']} ({round(item['bytes_freed'] / (1024 * 1024), 2)} MB)"
            for item in res.get("items", [])
        ]
        return {
            "status": "success" if res.get("success", True) else "failed",
            "summary": f"{'Preview: Would free' if context.simulated else 'Freed'} {freed_mb} MB from temporary/cache directories.",
            "message": res.get("message", ""),
            "dry_run": context.simulated,
            "effects": {
                "freed_mb": freed_mb,
                "items": res.get("items", []),
                "details": details or ["Scanned temporary and JOC cache directories"],
            },
        }


class ReduceVisualEffectsTweak(SystemTweak):
    """Sets Windows Explorer VisualFXSetting to Best Performance (reversible via HKCU)."""

    _REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects"
    _REG_VALUE = "VisualFXSetting"

    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request()
        is_dry = context.simulated
        prev_val = 0

        if os.name == "nt":
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._REG_PATH, 0, winreg.KEY_READ) as key:
                    val, _ = winreg.QueryValueEx(key, self._REG_VALUE)
                    prev_val = int(val)
            except Exception:
                prev_val = 0

        if is_dry:
            return {
                "status": "success",
                "summary": "Preview: Would switch Windows visual effects to Best Performance.",
                "dry_run": True,
                "effects": {
                    "previous_visual_fx": prev_val,
                    "target_visual_fx": 2,
                    "details": [
                        f"Current VisualFXSetting: {prev_val}",
                        "Target VisualFXSetting: 2 (Adjust for best performance)",
                    ],
                },
            }

        if os.name != "nt":
            return {
                "status": "partial",
                "summary": "Visual effects tweak skipped on non-Windows platform.",
                "dry_run": False,
                "effects": {"details": ["Windows registry not available"]},
            }

        try:
            import winreg
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, self._REG_PATH, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.SetValueEx(key, self._REG_VALUE, 0, winreg.REG_DWORD, 2)
            return {
                "status": "success",
                "summary": "Reduced UI visual effects to Best Performance mode.",
                "dry_run": False,
                "effects": {
                    "previous_visual_fx": prev_val,
                    "target_visual_fx": 2,
                    "details": [
                        f"Updated HKCU VisualFXSetting from {prev_val} to 2",
                        "Prior setting recorded for revert",
                    ],
                },
            }
        except Exception as exc:
            return {"status": "failed", "message": str(exc), "dry_run": False, "effects": {}}

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        raw = _extract_raw_effects(context)
        restore_val = int(raw.get("previous_visual_fx", 0) or 0)
        if os.name == "nt" and not context.simulated:
            try:
                import winreg
                with winreg.CreateKeyEx(
                    winreg.HKEY_CURRENT_USER, self._REG_PATH, 0, winreg.KEY_SET_VALUE
                ) as key:
                    winreg.SetValueEx(key, self._REG_VALUE, 0, winreg.REG_DWORD, restore_val)
            except Exception as exc:
                return {"status": "failed", "message": str(exc), "effects": {}}
        return {
            "status": "success",
            "summary": "Restored previous Windows visual effects preference.",
            "message": f"Restored VisualFXSetting={restore_val}",
            "effects": {"details": [f"Restored HKCU VisualFXSetting to {restore_val}"]},
        }


class DisableStartupAppsTweak(SystemTweak):
    """Backs up and disables non-critical HKCU Run startup entries with full restore on revert."""

    _RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def _backup_file(self):
        return get_persistent_path("startup_run_backup.json", "storage")

    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request()
        is_dry = context.simulated
        candidates: Dict[str, str] = {}

        if os.name == "nt":
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._RUN_KEY, 0, winreg.KEY_READ) as key:
                    idx = 0
                    while True:
                        try:
                            name, value, reg_type = winreg.EnumValue(key, idx)
                            idx += 1
                            if reg_type not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                                continue
                            lowered = name.lower()
                            if any(tok in lowered for tok in _PROTECTED_STARTUP_TOKENS):
                                continue
                            candidates[name] = str(value)
                        except OSError:
                            break
            except Exception:
                candidates = {}

        if is_dry:
            return {
                "status": "success",
                "summary": f"Preview: Found {len(candidates)} non-essential user startup app(s) eligible to disable.",
                "dry_run": True,
                "effects": {
                    "disabled_entries": candidates,
                    "details": [f"Would backup & disable startup entry: {k}" for k in candidates]
                    or ["No non-essential HKCU startup entries detected"],
                },
            }

        if os.name != "nt":
            return {
                "status": "partial",
                "summary": "Startup management skipped on non-Windows platform.",
                "dry_run": False,
                "effects": {"details": ["Windows registry not available"]},
            }

        disabled: Dict[str, str] = {}
        try:
            import winreg
            backup_path = self._backup_file()
            existing_backup: Dict[str, str] = {}
            if backup_path.exists():
                try:
                    existing_backup = json.loads(backup_path.read_text(encoding="utf-8"))
                except Exception:
                    existing_backup = {}

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                for name, cmd in candidates.items():
                    try:
                        winreg.DeleteValue(key, name)
                        disabled[name] = cmd
                        existing_backup[name] = cmd
                    except OSError:
                        continue

            backup_path.write_text(json.dumps(existing_backup, indent=2), encoding="utf-8")
            return {
                "status": "success",
                "summary": f"Disabled {len(disabled)} user startup application(s) with backup.",
                "dry_run": False,
                "effects": {
                    "disabled_entries": disabled,
                    "details": [f"Backed up and disabled: {k}" for k in disabled]
                    or ["No modifiable HKCU startup entries needed changes"],
                },
            }
        except Exception as exc:
            return {"status": "failed", "message": str(exc), "dry_run": False, "effects": {}}

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        raw = _extract_raw_effects(context)
        entries = raw.get("disabled_entries")
        if not isinstance(entries, dict) or not entries:
            backup_path = self._backup_file()
            if backup_path.exists():
                try:
                    entries = json.loads(backup_path.read_text(encoding="utf-8"))
                except Exception:
                    entries = {}
            else:
                entries = {}

        restored = 0
        if os.name == "nt" and not context.simulated and isinstance(entries, dict):
            try:
                import winreg
                with winreg.CreateKeyEx(
                    winreg.HKEY_CURRENT_USER, self._RUN_KEY, 0, winreg.KEY_SET_VALUE
                ) as key:
                    for name, cmd in entries.items():
                        winreg.SetValueEx(key, str(name), 0, winreg.REG_SZ, str(cmd))
                        restored += 1
            except Exception as exc:
                return {"status": "failed", "message": str(exc), "effects": {}}

        return {
            "status": "success",
            "summary": f"Restored {restored} startup application entry/entries.",
            "message": f"Restored {restored} HKCU Run startup entries",
            "effects": {"restored_count": restored, "details": [f"Restored {restored} startup entries"]},
        }


class OptimizeServicesTweak(SystemTweak):
    """Deprioritizes and trims working sets of non-critical background service processes."""

    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request()
        is_dry = context.simulated
        lowered: List[dict] = []
        priority_snapshot: Dict[str, int] = {}

        for proc in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if not name or name in _CRITICAL_PROCS or proc.pid == os.getpid():
                    continue
                mem_info = proc.info.get("memory_info")
                rss_mb = round((getattr(mem_info, "rss", 0) or 0) / (1024 * 1024), 1)
                if rss_mb < 80.0:
                    continue
                if not is_dry:
                    old_nice = int(proc.nice())
                    proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                    priority_snapshot[str(proc.pid)] = old_nice
                lowered.append({"pid": proc.pid, "name": proc.info.get("name") or name, "memory_mb": rss_mb})
                if len(lowered) >= 15:
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        return {
            "status": "success",
            "summary": f"{'Preview: Would rebalance' if is_dry else 'Rebalanced'} {len(lowered)} background service/daemon worker(s).",
            "dry_run": is_dry,
            "effects": {
                "processes_lowered": lowered,
                "priority_snapshot": priority_snapshot,
                "details": [
                    f"{'Would set' if is_dry else 'Set'} BELOW_NORMAL priority on {len(lowered)} high-memory background workers",
                    "Protected all critical Windows kernel and session hosts",
                ],
            },
        }

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        raw = _extract_raw_effects(context)
        snap = raw.get("priority_snapshot", {})
        restored = 0
        if not context.simulated and isinstance(snap, dict):
            for pid_str, prio in snap.items():
                try:
                    psutil.Process(int(pid_str)).nice(int(prio))
                    restored += 1
                except Exception:
                    continue
        return {
            "status": "success",
            "summary": f"Restored scheduling priority for {restored} background worker(s).",
            "message": f"Restored {restored} process priorities",
            "effects": {"priorities_restored": restored, "details": [f"Restored {restored} priorities"]},
        }


class DisableServiceTweak(SystemTweak):
    """Safely stops running non-essential Windows telemetry/indexing services with full revert."""

    def _find_running_optional_services(self) -> List[str]:
        running: List[str] = []
        if not hasattr(psutil, "win_service_iter"):
            return running
        wanted = {s.lower(): s for s in _OPTIONAL_CANDIDATE_SERVICES}
        try:
            for svc in psutil.win_service_iter():
                try:
                    sname = svc.name()
                    low = sname.lower()
                    if low in _CRITICAL_WINDOWS_SERVICES:
                        continue
                    if low in wanted and svc.status() == "running":
                        running.append(sname)
                except Exception:
                    continue
        except Exception:
            pass
        return running

    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request()
        is_dry = context.simulated
        targets = self._find_running_optional_services()

        if is_dry:
            return {
                "status": "success",
                "summary": f"Preview: {len(targets)} optional background service(s) eligible to pause.",
                "dry_run": True,
                "effects": {
                    "stopped_services": targets,
                    "details": [f"Would stop non-essential service: {s}" for s in targets]
                    or ["No optional telemetry/indexing services currently running"],
                },
            }

        if not _is_admin():
            return {
                "status": "partial",
                "summary": "Administrator privileges required to stop Windows services.",
                "message": "Run JOC as Administrator to stop Windows services.",
                "dry_run": False,
                "effects": {
                    "stopped_services": [],
                    "candidate_services": targets,
                    "details": ["Skipped sc stop because Administrator privileges are unavailable"],
                },
            }

        stopped: List[str] = []
        failed: List[dict] = []
        for svc_name in targets:
            if svc_name.lower() in _CRITICAL_WINDOWS_SERVICES:
                continue
            try:
                res = subprocess.run(["sc", "stop", svc_name], capture_output=True, text=True, timeout=6)
                if res.returncode == 0:
                    stopped.append(svc_name)
                else:
                    failed.append({"service": svc_name, "error": res.stderr.strip() or res.stdout.strip()})
            except Exception as exc:
                failed.append({"service": svc_name, "error": str(exc)})

        return {
            "status": "partial" if (failed and stopped) else ("success" if (stopped or not targets) else "failed"),
            "summary": f"Stopped {len(stopped)} non-essential background service(s).",
            "dry_run": False,
            "failed": failed,
            "effects": {
                "stopped_services": stopped,
                "details": [f"Stopped optional service: {s}" for s in stopped]
                or ["No optional services required stopping"],
            },
        }

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        raw = _extract_raw_effects(context)
        services = raw.get("stopped_services", [])
        restarted: List[str] = []
        if not context.simulated and _is_admin() and isinstance(services, list):
            for svc_name in services:
                try:
                    res = subprocess.run(["sc", "start", str(svc_name)], capture_output=True, timeout=6)
                    if res.returncode == 0:
                        restarted.append(str(svc_name))
                except Exception:
                    continue
        return {
            "status": "success",
            "summary": f"Restarted {len(restarted)} previously stopped service(s).",
            "message": f"Restarted {len(restarted)} service(s)",
            "effects": {"restarted_services": restarted, "details": [f"Restarted: {s}" for s in restarted]},
        }


register_tweak(
    HighPerformanceModeTweak(
        name="high_performance_mode",
        description="Unlock High Performance Windows power scheme with automatic previous-plan restore.",
        risk_level=RiskLevel.MODERATE,
        reversible=True,
    )
)

register_tweak(
    DiskCleanupTweak(
        name="disk_cleanup",
        description="Purge temporary files and JOC cache directories to reclaim disk space safely.",
        risk_level=RiskLevel.SAFE,
        reversible=False,
    )
)

register_tweak(
    ReduceVisualEffectsTweak(
        name="reduce_visual_effects",
        description="Switch Windows Explorer visual effects to Best Performance mode (reversible user setting).",
        risk_level=RiskLevel.SAFE,
        reversible=True,
    )
)

register_tweak(
    DisableStartupAppsTweak(
        name="disable_startup_apps",
        description="Backup and disable non-essential current-user startup applications.",
        risk_level=RiskLevel.MODERATE,
        reversible=True,
    )
)

register_tweak(
    OptimizeServicesTweak(
        name="optimize_services",
        description="Rebalance scheduling priorities of heavy non-critical background service workers.",
        risk_level=RiskLevel.SAFE,
        reversible=True,
    )
)

register_tweak(
    DisableServiceTweak(
        name="disable_service",
        description="Pause non-essential optional telemetry and indexing Windows services.",
        risk_level=RiskLevel.RISKY,
        reversible=True,
    )
)
