from typing import Any, Dict, List

import psutil

from services.optimizer.process_manager import is_protected
from utils.process_sampler import sample_processes

_cpu_count: int = psutil.cpu_count(logical=True) or 1


def get_top_processes(limit: int = 10) -> List[Dict[str, Any]]:
    """Return the top N processes sorted by CPU usage (0-100% of the whole CPU)."""
    processes = [
        {
            "pid": sample.pid,
            "name": sample.name,
            "cpu_percent": round(sample.cpu_percent / _cpu_count, 1),
            "memory_percent": round(sample.memory_percent, 1),
            "protected": is_protected(sample.pid, sample.name),
        }
        for sample in sample_processes()
    ]
    processes.sort(key=lambda process: (process["cpu_percent"], process["memory_percent"]), reverse=True)
    return processes[:limit]
