import time
from typing import List, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from models.system_models import (
    CpuStats,
    DiskStats,
    MemoryStats,
    NetworkStats,
    ProcessesResponse,
    ProcessInfoModel,
    SystemStatsResponse,
    LoadAverage,
)
from services.system_monitor import (
    get_cpu_stats,
    get_disk_stats,
    get_memory_stats,
    get_network_stats,
    get_top_processes,
)
from services.optimizer.power_mode import apply_system_mode, get_current_mode, mark_mode_user_selected
from storage.db import get_timeline_events, load_usage


router = APIRouter(prefix="/system", tags=["system"])


class SetModeRequest(BaseModel):
    mode: Literal["chill", "smart", "beast"]


@router.get("/stats", response_model=SystemStatsResponse)
def get_system_stats() -> SystemStatsResponse:
    """Return current CPU, memory, disk, and network statistics."""
    cpu_data = get_cpu_stats()
    memory_data = get_memory_stats()
    disk_data = get_disk_stats()
    network_data = get_network_stats()

    load_average_data = cpu_data.get("load_average")
    load_average_model = None
    if isinstance(load_average_data, dict):
        load_average_model = LoadAverage(**load_average_data)

    cpu_model = CpuStats(
        usage_percent=cpu_data["usage_percent"],
        per_core_usage=cpu_data["per_core_usage"],
        load_average=load_average_model,
    )
    memory_model = MemoryStats(**memory_data)
    disk_model = DiskStats(**disk_data)
    network_model = NetworkStats(**network_data)

    return SystemStatsResponse(
        cpu=cpu_model,
        memory=memory_model,
        disk=disk_model,
        network=network_model,
    )


@router.get("/processes", response_model=ProcessesResponse)
def get_top_processes_route(limit: int = 10) -> ProcessesResponse:
    """Return the top processes sorted by CPU usage."""
    raw_processes = get_top_processes(limit=limit)
    processes: List[ProcessInfoModel] = [ProcessInfoModel(**process) for process in raw_processes]
    return ProcessesResponse(top_processes=processes)

@router.get("/usage")
def get_usage(minutes: int = Query(60, ge=1, le=7 * 1440)):
    """Processor and memory use over time: saved once a minute, every reading for the last five."""
    from intelligence.monitor_loop import MonitorLoop

    now = time.time()
    since = now - minutes * 60
    monitor = MonitorLoop.get_instance()
    recent = [sample for sample in (monitor.recent_samples if monitor else ()) if sample["timestamp"] >= since]
    saved = load_usage(since)
    if minutes <= 60 and recent:
        saved = [row for row in saved if row["timestamp"] < recent[0]["timestamp"]] + recent
    return {"now": now, "points": saved}


@router.get("/timeline")
def get_timeline(limit: int = 50):
    """Return historical system timeline events."""
    events = get_timeline_events(limit=limit)
    return {"events": events}


from utils.execution_context import ExecutionContext

@router.post("/mode")
def set_system_mode(payload: SetModeRequest):
    """Switch the system operating mode (chill / smart / beast)."""
    # Create a context for the mode switch. Force LIVE as per existing logic.
    context = ExecutionContext.from_request(dry_run=False, mode="system_policy_update")
    result = apply_system_mode(payload.mode, context=context)
    if result.get("success"):
        mark_mode_user_selected()
    return result


@router.get("/mode")
def get_system_mode():
    """Return the current system operating mode."""
    return {"mode": get_current_mode()}
