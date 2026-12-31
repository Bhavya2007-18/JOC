from __future__ import annotations

import ctypes
import subprocess
import os
import logging
from typing import Dict, List, Optional

import psutil

from intelligence.constants import CRITICAL_PROCESSES as PROTECTED_NAMES
from ..models import RiskLevel
from .base import SystemTweak
from .context import ExecutionContext
from .registry import register_tweak
from .restore import (
    get_active_power_guid,
    get_foreground_pid,
    lower_priority,
    names,
    raw_effects,
    restore_priorities,
    set_power_plan,
    set_priority,
)
from utils.process_sampler import sample_processes

logger = logging.getLogger(__name__)

ULTIMATE_PERFORMANCE_GUID = "e9a42b02-d5df-448d-aa00-03f14749eb61"
HIGH_PERFORMANCE_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
POWER_SAVER_GUID = "a1841308-3541-4fab-bc81-f71556f20b4a"
MAX_LOWERED_PROCESSES = 50

# Critical system processes that should NEVER be killed or lowered in priority
CRITICAL_PROCESSES = {f"{name}{suffix}" for name in PROTECTED_NAMES for suffix in ("", ".exe")}

# Processes that are safe to kill/suspend for gaming performance
GAMING_KILLABLE = [
    "searchindexer.exe", "searchhost.exe", "onedrive.exe",
    "msedge.exe", "teams.exe", "skype.exe", "spotify.exe",
    "discord.exe", "slack.exe", "cortana.exe",
    "gamebarpresencewriter.exe", "yourphone.exe",
    "microsoftedgeupdate.exe", "googlechromeupdate.exe",
]

# Processes to hibernate/lower in priority for battery efficiency
BATTERY_REDUCE = [
    "searchindexer.exe", "onedrive.exe", "teams.exe",
    "discord.exe", "spotify.exe", "steam.exe",
]

def _get_process_info(proc) -> Optional[dict]:
    try:
        # Pre-check if process is still running
        if not proc.is_running():
            return None
        return {
            "pid": proc.pid,
            "name": proc.name(),
            "cpu_percent": 0.0, # Avoid first-call 0.0 logic issues
            "memory_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
        }
    except (psutil.NoSuchProcess, psutil.AccessDenied, Exception):
        return None

def _is_admin() -> bool:
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except (AttributeError, Exception):
        return False


def _is_service_running(name: str) -> bool:
    try:
        return psutil.win_service_get(name).status() == "running"
    except (psutil.Error, OSError, AttributeError):
        return False


def _purge_standby_list() -> (bool, str):
    """
    Purges Windows standby memory list via NtSetSystemInformation.
    Requires administrator privileges.
    """
    try:
        # SYSTEM_INFORMATION_CLASS.SystemMemoryListInformation
        system_memory_list_information = 80
        # MEMORY_LIST_COMMAND.MemoryPurgeStandbyList
        memory_purge_standby_list = 4

        command = ctypes.c_ulong(memory_purge_standby_list)
        status = ctypes.windll.ntdll.NtSetSystemInformation(
            system_memory_list_information,
            ctypes.byref(command),
            ctypes.sizeof(command),
        )
        if status == 0:
            return True, "Standby list purged"
        return False, f"NtSetSystemInformation failed with NTSTATUS {status}"
    except Exception as exc:
        return False, f"Standby purge error: {str(exc)}"


# ─── COMBAT MODE ─────────────────────────────────────────────────────────────

class GamingBoost(SystemTweak):
    """
    ⚔️ Combat Mode: Maximum performance protocol.
    Kills background bloat, boosts foreground app priority, and locks ultimate power.
    """
    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        try:
            context = context or ExecutionContext.from_request()
            killed: List[dict] = []
            lowered: List[dict] = []
            boosted: Optional[dict] = None
            failed: List[dict] = []
            priority_snapshot: Dict[str, dict] = {}
            previous_power_guid = get_active_power_guid()
            boosted_selection = "memory_fallback"

            is_dry = context.dry_run

            # 1. Kill background bloat
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    name = (proc.info.get("name") or "").lower()
                    if name in GAMING_KILLABLE:
                        info = _get_process_info(proc)
                        if info:
                            if not is_dry:
                                proc.kill()
                            killed.append(info)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                except Exception as e:
                    failed.append({"name": "process_kill", "error": str(e)})

            # 2. CPU Priority Management
            rss_by_pid = {sample.pid: sample.rss_bytes for sample in sample_processes()}
            app_candidates = []
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    name = (proc.info.get("name") or "").lower()
                    if name in CRITICAL_PROCESSES or proc.pid == os.getpid():
                        continue
                    app_candidates.append(proc)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            
            app_candidates.sort(key=lambda p: rss_by_pid.get(p.pid, 0), reverse=True)

            if app_candidates:
                foreground_pid = get_foreground_pid()
                top_proc = next((p for p in app_candidates if p.pid == foreground_pid), None)
                if top_proc is not None:
                    boosted_selection = "foreground_window"
                else:
                    # Largest memory process when the active window process is unavailable
                    top_proc = app_candidates[0]

                try:
                    top_name = top_proc.name().lower()
                    if not is_dry:
                        set_priority(top_proc, psutil.HIGH_PRIORITY_CLASS, priority_snapshot)
                    boosted = _get_process_info(top_proc)
                except psutil.Error:
                    top_name = ""

                # Starve others, but never the boosted app or its own helper processes
                others = [
                    p for p in app_candidates
                    if p.pid != top_proc.pid and (p.info.get("name") or "").lower() != top_name
                ]
                for proc in others[:MAX_LOWERED_PROCESSES]:
                    try:
                        if not is_dry and not lower_priority(
                            proc, psutil.BELOW_NORMAL_PRIORITY_CLASS, priority_snapshot
                        ):
                            continue
                        info = _get_process_info(proc)
                        if info:
                            lowered.append(info)
                    except (psutil.Error, OSError):
                        continue

            # 3. Power Plan Override
            if not is_dry:
                if set_power_plan(ULTIMATE_PERFORMANCE_GUID):
                    power_result = "Ultimate Performance"
                elif set_power_plan(HIGH_PERFORMANCE_GUID):
                    power_result = "High Performance"
                else:
                    power_result = "Unchanged (no performance plan on this PC)"
            else:
                power_result = "Preview: Ultimate Performance"

            return {
                "status": "success",
                "summary": f"Gave {boosted['name'] if boosted else 'your active app'} high priority, lowered {len(lowered)} background apps and closed {len(killed)}.",
                "dry_run": is_dry,
                "effects": {
                    "processes_killed": killed,
                    "processes_lowered": [l for l in lowered if l][:10],
                    "foreground_boosted": boosted,
                    "boosted_selection": boosted_selection,
                    "priority_snapshot": priority_snapshot,
                    "power_plan": power_result,
                    "previous_guid": previous_power_guid,
                    "details": [
                        f"{boosted['name'] if boosted else 'Your active app'} gets high priority",
                        f"{len(lowered)} background apps get lower priority",
                        f"{len(killed)} background apps are closed",
                        f"Power State: {power_result}",
                    ],
                }
            }
        except Exception as e:
            logger.error(f"Combat Mode Failure: {e}")
            return {"status": "error", "message": f"Gaming boost failed: {e}", "dry_run": context.dry_run}

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        raw = raw_effects(context)
        closed = names(raw.get("processes_killed") or [])
        restored, failed = 0, []

        if not context.simulated:
            restored, failed = restore_priorities(raw.get("priority_snapshot"))
            previous_guid = raw.get("previous_guid")
            if previous_guid and not set_power_plan(str(previous_guid)):
                failed.append({"name": "power_plan", "error": f"Could not restore {previous_guid}"})

        details = [f"Restored {restored} process priorities", "Previous power plan restored"]
        if closed:
            details.append(f"Closed apps are not reopened: {', '.join(closed)}")
        return {
            "status": "success",
            "message": "Gaming boost undone. Priorities and power plan restored.",
            "failed": failed,
            "effects": {
                "priorities_restored": restored,
                "priorities_restore_failed": len(failed),
                "not_reopened": closed,
                "details": details,
            },
        }

# ─── STEALTH MODE ────────────────────────────────────────────────────────────

class BatterySaver(SystemTweak):
    """
    🕶️ Stealth Mode: Efficiency protocol.
    Hibernates sync tasks, throtles background threads, and enables deep power saving.
    """
    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        try:
            context = context or ExecutionContext.from_request()
            lowered: List[dict] = []
            is_dry = context.dry_run
            service_result = "Unchanged"
            paused_services: List[str] = []
            priority_snapshot: Dict[str, dict] = {}
            previous_power_guid = get_active_power_guid()

            # 1. Hibernate heavy background protocols
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    name = (proc.info.get("name") or "").lower()
                    if name in BATTERY_REDUCE:
                        info = _get_process_info(proc)
                        if info:
                            if is_dry or lower_priority(proc, psutil.IDLE_PRIORITY_CLASS, priority_snapshot):
                                lowered.append(info)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            # 2. Windows Update service pause
            if not is_dry and _is_admin() and _is_service_running("wuauserv"):
                try:
                    stopped = subprocess.run(["sc", "stop", "wuauserv"], capture_output=True, timeout=5)
                    if stopped.returncode == 0:
                        paused_services.append("wuauserv")
                        service_result = "Paused"
                    else:
                        service_result = "Failed"
                except (OSError, subprocess.SubprocessError):
                    service_result = "Failed"
            elif is_dry:
                service_result = "Preview: Pause Suggested"

            # 3. Power plan switch
            if not is_dry:
                if set_power_plan(POWER_SAVER_GUID):
                    power_result = "Power Saver Active"
                else:
                    power_result = "Unchanged (no Power Saver plan on this PC)"
            else:
                power_result = "Preview: Power Saver"

            return {
                "status": "success",
                "summary": f"Battery saver is on. {len(lowered)} background apps now run at the lowest priority.",
                "dry_run": is_dry,
                "effects": {
                    "processes_lowered": lowered,
                    "processes_suspended": lowered,
                    "priority_snapshot": priority_snapshot,
                    "paused_services": paused_services,
                    "previous_guid": previous_power_guid,
                    "power_plan": power_result,
                    "service_changes": service_result,
                    "details": [
                        f"{len(lowered)} background apps run at the lowest priority",
                        f"Windows Update: {service_result}",
                        f"Power State: {power_result}",
                    ],
                }
            }
        except Exception as e:
            return {"status": "error", "message": f"Battery saver failed: {e}"}

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        raw = raw_effects(context)
        restored, failed = 0, []

        if not context.simulated:
            restored, failed = restore_priorities(raw.get("priority_snapshot"))
            for service in raw.get("paused_services") or []:
                try:
                    started = subprocess.run(["sc", "start", str(service)], capture_output=True, timeout=5)
                    if started.returncode != 0:
                        failed.append({"service": service, "error": "Run JOC as Administrator to restart it"})
                except (OSError, subprocess.SubprocessError) as exc:
                    failed.append({"service": service, "error": str(exc)})
            previous_guid = raw.get("previous_guid")
            if previous_guid and not set_power_plan(str(previous_guid)):
                failed.append({"name": "power_plan", "error": f"Could not restore {previous_guid}"})

        return {
            "status": "success",
            "message": "Battery saver undone. Priorities and power plan restored.",
            "failed": failed,
            "effects": {
                "priorities_restored": restored,
                "details": [f"Restored {restored} process priorities", "Previous power plan restored"],
            },
        }

# ─── NEURAL SYNC ─────────────────────────────────────────────────────────────

class PerformanceBoost(SystemTweak):
    """
    ⚡ Neural Sync: Adaptive optimization.
    Throttles runaway processes and protects critical system nodes using telemetry.
    """
    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        try:
            context = context or ExecutionContext.from_request()
            lowered: List[dict] = []
            protected_count = 0
            is_dry = context.dry_run
            
            # Simple heuristic threshold
            CPU_THRESHOLD = 30.0

            priority_snapshot: Dict[str, dict] = {}
            skipped_pids = {0, os.getpid(), get_foreground_pid()}

            for sample in sample_processes():
                if sample.name.lower() in CRITICAL_PROCESSES:
                    protected_count += 1
                    continue
                if sample.cpu_percent <= CPU_THRESHOLD or sample.pid in skipped_pids:
                    continue
                try:
                    proc = psutil.Process(sample.pid)
                    info = _get_process_info(proc)
                    if not info:
                        continue
                    info["cpu_percent"] = sample.cpu_percent
                    if is_dry or lower_priority(proc, psutil.BELOW_NORMAL_PRIORITY_CLASS, priority_snapshot):
                        lowered.append(info)
                except (psutil.Error, OSError):
                    continue

            return {
                "status": "success",
                "summary": f"Lowered the priority of {len(lowered)} busy background apps.",
                "dry_run": is_dry,
                "effects": {
                    "processes_lowered": lowered,
                    "protected_count": protected_count,
                    "priority_snapshot": priority_snapshot,
                    "details": [
                        f"{len(lowered)} busy background apps get lower priority",
                        f"{protected_count} Windows processes left alone",
                    ],
                }
            }
        except Exception as e:
            return {"status": "error", "message": f"Could not lower priorities: {e}"}

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        context = context or ExecutionContext.from_request(mode="revert")
        restored, failed = 0, []
        if not context.simulated:
            restored, failed = restore_priorities(raw_effects(context).get("priority_snapshot"))
        return {
            "status": "success",
            "message": f"Restored {restored} app priorities.",
            "failed": failed,
            "effects": {
                "priorities_restored": restored,
                "details": [f"Restored {restored} process priorities"],
            },
        }

# ─── MEMORY FLUSH ────────────────────────────────────────────────────────────

class CleanRAM(SystemTweak):
    """
    💎 Memory Flush: Emergency recovery.
    Purges standby cache and trims working sets to recover RAM instantly.
    """
    def apply(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        try:
            context = context or ExecutionContext.from_request()
            is_dry = context.dry_run
            mem_before = psutil.virtual_memory()
            freed_processes: List[dict] = []
            failed: List[dict] = []
            cache_result = "Not attempted"
            estimated_reclaim_mb = 0.0

            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    name = (proc.info.get("name") or "").lower()
                    if name in CRITICAL_PROCESSES:
                        continue

                    rss_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
                    if is_dry:
                        # Conservative reclaim estimate: 12% of current working set
                        estimated_reclaim_mb += max(0.0, rss_mb * 0.12)
                        if rss_mb >= 80:
                            freed_processes.append(
                                {"pid": proc.pid, "name": name, "memory_mb": rss_mb}
                            )
                        continue

                    # EmptyWorkingSet requires PROCESS_SET_QUOTA and query permissions.
                    process_set_quota = 0x0100
                    process_query_limited_info = 0x1000
                    desired_access = process_set_quota | process_query_limited_info
                    handle = ctypes.windll.kernel32.OpenProcess(desired_access, False, proc.pid)
                    if not handle:
                        failed.append({"pid": proc.pid, "name": name, "error": "OpenProcess failed"})
                        continue
                    try:
                        result = ctypes.windll.psapi.EmptyWorkingSet(handle)
                        if result:
                            freed_processes.append({"pid": proc.pid, "name": name, "memory_mb": rss_mb})
                        else:
                            failed.append(
                                {"pid": proc.pid, "name": name, "error": "EmptyWorkingSet failed"}
                            )
                    finally:
                        ctypes.windll.kernel32.CloseHandle(handle)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                except Exception as exc:
                    failed.append({"name": "process_trim", "error": str(exc)})

            if is_dry:
                cache_result = "Preview: Standby purge estimate only"
            else:
                # 2. Clear Standby (Requires Admin)
                if _is_admin():
                    ok, detail = _purge_standby_list()
                    cache_result = detail if ok else f"Failed: {detail}"
                else:
                    cache_result = "Skipped (Admin required)"

            mem_after = psutil.virtual_memory()
            if is_dry:
                freed_mb = round(estimated_reclaim_mb, 1)
            else:
                freed_mb = round(max(0, (mem_after.available - mem_before.available) / (1024 * 1024)), 1)

            return {
                "status": "success",
                "summary": f"{'Could free about' if is_dry else 'Freed'} {freed_mb} MB of memory.",
                "dry_run": is_dry,
                "failed": failed,
                "effects": {
                    "memory_before_percent": mem_before.percent,
                    "memory_after_percent": mem_after.percent,
                    "freed_mb": freed_mb,
                    "processes_cleaned": freed_processes[:20] if not is_dry else freed_processes[:20],
                    "estimated": is_dry,
                    "failed_count": len(failed),
                    "details": [
                        f"Asked {len(freed_processes)} apps to release unused memory",
                        f"Memory in use: {mem_before.percent}% before, {mem_after.percent}% after",
                        f"Windows memory cache: {cache_result}",
                    ],
                }
            }
        except Exception as e:
            return {"status": "error", "message": f"Could not free memory: {e}"}

    def revert(self, context: Optional[ExecutionContext] = None) -> Dict[str, object]:
        return {"status": "success", "message": "Nothing to undo. Apps take memory back as they need it."}

# ─── REGISTRATION ─────────────────────────────────────────────────────────────

register_tweak(GamingBoost(
    name="gaming_boost",
    description="Closes background apps, gives your active app priority and switches to the fastest power plan.",
    risk_level=RiskLevel.RISKY,
    reversible=True,
))

register_tweak(BatterySaver(
    name="battery_saver",
    description="Runs background apps at the lowest priority, pauses Windows Update and switches to the power saver plan.",
    risk_level=RiskLevel.SAFE,
    reversible=True,
))

register_tweak(PerformanceBoost(
    name="performance_boost",
    description="Lowers the priority of background apps that are using a lot of processor time.",
    risk_level=RiskLevel.MODERATE,
    reversible=True,
))

register_tweak(CleanRAM(
    name="clean_ram",
    description="Asks apps to release memory they are not using and clears the Windows standby cache.",
    risk_level=RiskLevel.SAFE,
    reversible=False,
))
