from fastapi import APIRouter, HTTPException, Body
from typing import Dict, Any
from autonomy.audit_log import AuditLogger
from intelligence.config import DRY_RUN
from intelligence.monitor_loop import MonitorLoop
from utils.execution_context import ExecutionContext
from utils.logger import get_logger

logger = get_logger("api.autonomy")
router = APIRouter(prefix="/autonomy", tags=["autonomy"])


def _get_monitor() -> MonitorLoop:
    monitor = MonitorLoop.get_instance()
    if not monitor:
        raise HTTPException(status_code=500, detail="MonitorLoop not initialized")
    return monitor


@router.get("/status")
def get_autonomy_status():
    monitor = _get_monitor()
    orchestrator = monitor.autonomy_orchestrator
    return {
        "enabled": orchestrator.enabled,
        # With JOC_DRY_RUN on, Autopilot only records what it would do.
        "practice": DRY_RUN,
        "health": orchestrator.get_health(),
        "latest": monitor.latest_autonomy_state,
    }


@router.post("/enable")
def enable_autonomy():
    monitor = _get_monitor()
    monitor.autonomy_orchestrator.set_enabled(True)
    return {"success": True, "enabled": True}


@router.post("/disable")
def disable_autonomy():
    monitor = _get_monitor()
    monitor.autonomy_orchestrator.set_enabled(False)
    return {"success": True, "enabled": False}


@router.post("/toggle")
def toggle_autonomy(enabled: bool = Body(..., embed=True)):
    monitor = _get_monitor()
    monitor.autonomy_orchestrator.set_enabled(enabled)
    return {"success": True, "enabled": enabled}


@router.get("/audit/history")
def get_audit_history(limit: int = 100):
    logs = list(reversed(AuditLogger.get_instance().get_history(max(1, limit))))
    return {"audit": logs}


@router.post("/force_action")
def force_action(action_data: Dict[str, Any]):
    """
    Force a specific action to be executed by the autonomy engine immediately.
    Example: {"action": "kill_process", "target": "notepad.exe", "pid": 1234}
    """
    monitor = _get_monitor()
    payload = dict(action_data)
    payload.setdefault("confidence", 1.0)
    payload.setdefault("autopilot_mode", "aggressive")
    context = ExecutionContext.from_request(
        dry_run=payload.get("dry_run"),
        mode="autonomy",
    )
    result = monitor.autonomy_orchestrator.action_engine.execute(payload, context=context)
    return {"success": True, "result": result}

@router.post("/inject_intelligence")
def inject_intelligence(payload: Dict[str, Any]):
    """
    Replace parts of the intelligence for the next monitor tick, to demonstrate
    autonomy behavior. Actions taken on injected data are always simulated.
    """
    _get_monitor().inject_intelligence(payload)
    return {"success": True, "simulated": True, "message": "Intelligence injected for next tick"}


@router.post("/reset_learning")
def reset_learning():
    """Forget all learned action outcomes and weights."""
    learning_engine = _get_monitor().autonomy_orchestrator.learning_engine
    learning_engine.reset()
    learning_engine.save()
    return {"success": True, "message": "Learning weights reset"}
