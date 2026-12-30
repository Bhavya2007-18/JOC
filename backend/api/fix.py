from typing import Any, Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from intelligence.fixer import FixEngine
from services.optimizer.process_manager import kill_process_safe
from utils.execution_context import ExecutionContext

router = APIRouter()
engine = FixEngine()


class FixRequest(BaseModel):
    action: str
    target: Optional[str] = None
    pid: Optional[int] = None
    parameters: Optional[Dict[str, Any]] = None
    dry_run: Optional[bool] = None
    confirm_high_risk: bool = False


@router.post("/fix")
def apply_fix(request: FixRequest):
    context = ExecutionContext.from_request(
        dry_run=request.dry_run,
        confirmed_high_risk=request.confirm_high_risk,
    )
    resolved_pid = request.pid
    if resolved_pid is None and isinstance(request.parameters, dict):
        raw_pid = request.parameters.get("pid")
        if isinstance(raw_pid, int):
            resolved_pid = raw_pid

    if request.action == "kill_process":
        if resolved_pid:
            return kill_process_safe(resolved_pid, context=context)
        if request.target:
            res = engine.kill_process_by_name(request.target, context=context)
            ok = "error" not in res and (bool(res.get("killed_pids")) or context.simulated)
            return {
                "success": ok,
                "dry_run": context.simulated,
                "message": res.get("error") or res.get("warning") or f"Terminated {request.target}",
                "action_id": res.get("action_id"),
                "result": res,
            }
        return {
            "success": False,
            "dry_run": context.simulated,
            "message": "PID or target process name required for safe process termination",
            "error": "PID required for safe process termination",
        }

    if request.action == "system_tweak":
        if not request.target:
            return {
                "success": False,
                "dry_run": context.simulated,
                "message": "Tweak target name required",
                "error": "Tweak target name required",
            }
        res = engine.execute_tweak(
            request.target,
            context=context,
            dry_run=context.dry_run,
            confirm_high_risk=request.confirm_high_risk,
        )
        inner = res.get("result", {}) if isinstance(res, dict) else {}
        status = str(inner.get("status", "")).lower()
        ok = status in {"success", "partial"}
        return {
            "success": ok,
            "dry_run": bool(inner.get("dry_run", context.simulated)),
            "simulated": bool(inner.get("simulated", context.simulated)),
            "message": inner.get("summary") or inner.get("message") or f"Executed {request.target}",
            "action_id": res.get("action_id"),
            "result": inner,
        }

    return {
        "success": False,
        "dry_run": context.simulated,
        "message": f"Unsupported action: {request.action}",
        "error": "Unsupported action",
    }
