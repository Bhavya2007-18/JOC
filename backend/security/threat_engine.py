"""Rule-based threat detection from process signals."""

from security.sec_config import IGNORE_SYSTEM_PROCESSES
from security.sec_models import ProcessInfo, ThreatItem, ThreatSeverity


def detect_threats(
    processes: list[ProcessInfo],
    network_report: dict | None = None,
) -> list[ThreatItem]:
    """Convert analyzed processes into structured threat items."""
    threats: list[ThreatItem] = []
    seen: set[tuple[str, str]] = set()

    for proc in processes:
        name = (proc.name or "unknown").lower()

        # Checked before the ignore list: impostors pick exactly those names.
        if proc.classification == "masquerading":
            category = "masquerading_process"
            key = (name, category)
            if key not in seen:
                threats.append(
                    ThreatItem(
                        id=f"{proc.pid}_{category}",
                        category=category,
                        severity=ThreatSeverity.HIGH,
                        title="Process Impersonating a Trusted Program",
                        description=(
                            f"{proc.name} (PID {proc.pid}) uses a trusted name but its file could not be "
                            f"confirmed as the real program: {proc.exe_path}"
                        ),
                        pid=proc.pid,
                        process_name=proc.name,
                    )
                )
                seen.add(key)
            continue

        if name in IGNORE_SYSTEM_PROCESSES:
            continue

        if proc.classification == "known_safe":
            continue

        process_name = name

        if proc.classification == "suspicious":
            category = "suspicious_process"
            threat_id = f"{proc.pid}_{category}".lower()
            key = (process_name, category)
            if key not in seen:
                threats.append(
                    ThreatItem(
                        id=threat_id,
                        category=category,
                        severity=ThreatSeverity.HIGH,
                        title="Suspicious Process Detected",
                        description=(
                            f"Process {proc.name} flagged as suspicious "
                            f"(CPU: {proc.cpu_percent:.1f}%, RAM: {proc.ram_mb:.1f} MB)."
                        ),
                        pid=proc.pid,
                        process_name=proc.name,
                    )
                )
                seen.add(key)

        if proc.classification == "unknown" and proc.cpu_percent > 1:
            category = "unknown_process"
            threat_id = f"{proc.pid}_{category}".lower()
            key = (process_name, category)
            if key not in seen:
                threats.append(
                    ThreatItem(
                        id=threat_id,
                        category=category,
                        severity=ThreatSeverity.MEDIUM,
                        title="Unknown Process",
                        description=(
                            f"Process {proc.name} (PID {proc.pid}) is not recognized."
                        ),
                        pid=proc.pid,
                        process_name=proc.name,
                    )
                )
                seen.add(key)

        if proc.is_idle:
            category = "idle_resource_hog"
            threat_id = f"{proc.pid}_{category}".lower()
            key = (process_name, category)
            if key not in seen:
                threats.append(
                    ThreatItem(
                        id=threat_id,
                        category=category,
                        severity=ThreatSeverity.MEDIUM,
                        title="Idle Resource Usage",
                        description=(
                            f"Process {proc.name} is mostly idle with low CPU but "
                            f"high RAM usage ({proc.ram_mb:.1f} MB)."
                        ),
                        pid=proc.pid,
                        process_name=proc.name,
                    )
                )
                seen.add(key)

        if proc.is_background and proc.classification == "suspicious":
            category = "background_suspicious"
            threat_id = f"{proc.pid}_{category}".lower()
            key = (process_name, category)
            if key not in seen:
                threats.append(
                    ThreatItem(
                        id=threat_id,
                        category=category,
                        severity=ThreatSeverity.HIGH,
                        title="Suspicious Background Activity",
                        description=(
                            f"Suspicious background process {proc.name} detected "
                            f"(PID {proc.pid})."
                        ),
                        pid=proc.pid,
                        process_name=proc.name,
                    )
                )
                seen.add(key)

    if isinstance(network_report, dict):
        for app in network_report.get("unknown_network_apps", []):
            if not isinstance(app, dict):
                continue
            pid = app.get("pid")
            raw_name = str(app.get("process_name") or "unknown")
            norm_name = raw_name.lower()
            if norm_name in IGNORE_SYSTEM_PROCESSES:
                continue
            conn_count = int(app.get("connection_count", 1) or 1)
            category = "unknown_network_activity"
            key = (norm_name, category)
            if key not in seen:
                threats.append(
                    ThreatItem(
                        id=f"{pid}_{category}".lower(),
                        category=category,
                        severity=ThreatSeverity.HIGH if conn_count >= 5 else ThreatSeverity.MEDIUM,
                        title="Unrecognized Network Activity",
                        description=(
                            f"Process {raw_name} (PID {pid}) holds "
                            f"{conn_count} active network connection(s)."
                        ),
                        pid=pid,
                        process_name=raw_name,
                    )
                )
                seen.add(key)

    return threats
