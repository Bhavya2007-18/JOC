"""Network collection and behavior analysis stage."""

import importlib

from .sec_utils import current_timestamp, safe_connection_pid


def collect_network_connections() -> list[dict]:
    """Collect network connection snapshots from psutil."""
    try:
        psutil = importlib.import_module("psutil")
        raw_conns = psutil.net_connections(kind="inet")
    except Exception:
        return []

    items: list[dict] = []
    for conn in raw_conns:
        items.append(
            {
                "pid": safe_connection_pid(conn),
                "status": str(getattr(conn, "status", "UNKNOWN") or "UNKNOWN"),
            }
        )
    return items


def analyze_network(process_analysis) -> dict:
    """Find unknown or suspicious processes that hold active network connections."""
    connections = collect_network_connections()
    proc_by_pid: dict[int, str] = {}
    flagged_pids: set[int] = set()

    if isinstance(process_analysis, dict):
        for process in process_analysis.get("unknown_processes", []):
            pid = process.get("pid")
            if isinstance(pid, int):
                flagged_pids.add(pid)
                proc_by_pid[pid] = str(process.get("name") or "unknown")
    elif isinstance(process_analysis, list):
        for proc in process_analysis:
            pid = getattr(proc, "pid", None)
            classification = getattr(proc, "classification", "unknown")
            if isinstance(pid, int) and classification in {"unknown", "suspicious", "masquerading"}:
                flagged_pids.add(pid)
                proc_by_pid[pid] = str(getattr(proc, "name", "unknown") or "unknown")

    counts_by_pid: dict[int, int] = {}
    for conn in connections:
        pid = conn.get("pid")
        status = str(conn.get("status", "NONE")).upper()
        if pid in flagged_pids and status not in {"NONE", ""}:
            counts_by_pid[pid] = counts_by_pid.get(pid, 0) + 1

    unknown_network_apps = [
        {
            "pid": pid,
            "process_name": proc_by_pid.get(pid, "unknown"),
            "connection_count": count,
        }
        for pid, count in sorted(counts_by_pid.items(), key=lambda x: x[1], reverse=True)
    ]

    return {
        "timestamp": current_timestamp(),
        "total_connections": len(connections),
        "connections": connections[:100],
        "unknown_network_apps": unknown_network_apps,
    }
