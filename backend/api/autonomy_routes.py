from fastapi import APIRouter, HTTPException, Body
from typing import Dict, Any
from autonomy.audit_log import AuditLogger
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
    Inject fake intelligence into the monitor loop for the next tick.
    Useful for triggering specific autonomy behaviors in demos.
    """
    monitor = MonitorLoop.get_instance()
    if not monitor:
        raise HTTPException(status_code=500, detail="MonitorLoop not initialized")
        
    # We override the latest_intelligence which will be picked up by the next autonomy tick
    # if it's currently sleeping.
    monitor.latest_intelligence.update(payload)
    return {"success": True, "message": "Intelligence injected for next tick"}

@router.post("/reset_learning")
def reset_learning():
    """
    Resets the learning engine's weights and outcomes.
    """
    monitor = MonitorLoop.get_instance()
    if not monitor:
        raise HTTPException(status_code=500, detail="MonitorLoop not initialized")
        
    monitor.autonomy_orchestrator.learning_engine.outcomes = {}
    monitor.autonomy_orchestrator.learning_engine.weights = {
        action: 1.0 for action in monitor.autonomy_orchestrator.decision_engine.ACTION_CATALOG
    }
    return {"success": True, "message": "Learning weights reset"}
