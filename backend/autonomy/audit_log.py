import time
from typing import Dict, List, Optional

class AuditLogger:
    """
    Audit Logger for the Sentinel Engine.
    Provides a queryable, deterministic record of autonomous decisions and outcomes
    for replay and debugging purposes.
    """
    _instance = None
    
    def __init__(self):
        self.logs = []
        
    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = AuditLogger()
        return cls._instance
        
    def record_tick(
        self,
        state: Dict,
        decision: Optional[Dict],
        feedback: Optional[Dict],
        action: Optional[Dict] = None,
    ):
        """Records a single tick in the autonomy loop."""
        cpu_val = state.get("cpu", state.get("cpu_usage", 0))
        ram_val = state.get("ram", state.get("ram_usage", 0))
        threat_val = state.get("threat_score", state.get("threat", state.get("threat_level", 0)))
        action_name = (decision or {}).get("action", "no_action")
        target_name = (decision or {}).get("target")
        reason_text = (decision or {}).get("reason", "")
        action_status = (action or {}).get("status")
        summary = f"{action_name}" + (f" -> {target_name}" if target_name else "")
        if action_status:
            summary += f" [{action_status}]"

        log_entry = {
            "timestamp": time.time(),
            "decision_type": str(action_name).upper(),
            "action_taken": f"{summary} | {reason_text}".strip(" |"),
            "reasoning": reason_text,
            "state_snapshot": {
                "cpu": cpu_val,
                "ram": ram_val,
                "threat": threat_val,
            },
            "decision": decision,
            "action": action,
            "feedback": feedback,
        }
        self.logs.append(log_entry)
        
        # Prevent memory leak over long sim sessions
        if len(self.logs) > 1000:
            self.logs.pop(0)
            
    def get_history(self, limit: int = 100) -> List[Dict]:
        """Fetch the most recent logs."""
        return self.logs[-limit:]
        
    def clear(self):
        """Purge the audit log."""
        self.logs = []
