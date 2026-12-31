"""Alert generation and persistence for security monitoring."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone


def check_for_alert(result: dict) -> dict | None:
    """Build an alert payload from a security result when thresholds are met."""
    risk_score = int(result.get("risk_score", 0) or 0)
    threats = result.get("threats", [])
    
    # Extract primary threat details if available
    primary_threat = threats[0] if threats else None
    title = primary_threat.get("title") if primary_threat else "High Registry Anomaly" if risk_score >= 70 else "Elevated Risk Detected"
    message = primary_threat.get("description") if primary_threat else f"System risk score reached {risk_score}%."

    if risk_score >= 70:
        return {
            "type": "HIGH_RISK",
            "title": title,
            "message": message,
            "severity": "critical",
            "risk_score": risk_score,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    if risk_score >= 40:
        return {
            "type": "MEDIUM_RISK",
            "title": title,
            "message": message,
            "severity": "medium",
            "risk_score": risk_score,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    return None


def save_alert(alert: dict) -> None:
    """Append an alert to the JSON alert log, retaining only the last 50 entries."""
    from utils.paths import get_persistent_path

    alert_path = get_persistent_path("security_alerts.json", "logs")
    alerts_file = str(alert_path)
    os.makedirs(str(alert_path.parent), exist_ok=True)

    if os.path.exists(alerts_file):
        try:
            with open(alerts_file, "r", encoding="utf-8") as file:
                existing = json.load(file)
            alerts = existing if isinstance(existing, list) else []
        except (json.JSONDecodeError, OSError):
            alerts = []
    else:
        alerts = []

    alerts.append(alert)
    alerts = alerts[-50:]

    try:
        with open(alerts_file, "w", encoding="utf-8") as file:
            json.dump(alerts, file, indent=2)
    except OSError:
        return
