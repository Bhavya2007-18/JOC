"""End-to-end smoke verification suite for JOC Sentinel Engine backend."""

import json
import os
import sys
from pathlib import Path

os.environ["JOC_DRY_RUN"] = "true"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

import main as app_main
from intelligence.tweaks.registry import get_all_tweaks
from storage.db import init_db

init_db()
client = TestClient(app_main.app)

EXPECTED_TWEAKS = {
    "gaming_boost",
    "battery_saver",
    "performance_boost",
    "clean_ram",
    "high_performance_mode",
    "disk_cleanup",
    "reduce_visual_effects",
    "disable_startup_apps",
    "optimize_services",
    "disable_service",
}


def test_tweak_registry_and_dry_run_execution():
    registered_names = {t.name for t in get_all_tweaks()}
    assert EXPECTED_TWEAKS.issubset(registered_names)

    list_res = client.get("/tweak/list")
    assert list_res.status_code == 200
    listed_ids = {item["id"] for item in list_res.json().get("tweaks", [])}
    assert EXPECTED_TWEAKS.issubset(listed_ids)

    for tweak_name in EXPECTED_TWEAKS:
        res = client.post(
            "/tweak/execute",
            json={"tweak_name": tweak_name, "dry_run": True, "confirm_high_risk": True},
        )
        assert res.status_code == 200
        payload = res.json()
        inner = payload.get("result", payload)
        assert inner.get("status") in {"success", "partial"}
        assert inner.get("dry_run") is True


def test_monitor_tick_and_websocket_json_serialization():
    intel = app_main.monitor.run_once()
    assert isinstance(intel, dict)
    encoded = jsonable_encoder(intel)
    serialized = json.dumps(encoded)
    assert isinstance(serialized, str) and len(serialized) > 10

    causal = intel.get("causal_graph", {})
    assert "edges" in causal
    assert "root_cause_node" in causal


def test_report_autonomy_thermal_and_training_endpoints():
    report_res = client.get("/report/")
    assert report_res.status_code == 200
    report_body = report_res.json()
    assert "narrative" in report_body
    assert "intelligence_memory" in report_body

    status_res = client.get("/autonomy/status")
    assert status_res.status_code == 200
    assert "enabled" in status_res.json()

    enable_res = client.post("/autonomy/enable")
    assert enable_res.status_code == 200 and enable_res.json()["enabled"] is True

    disable_res = client.post("/autonomy/disable")
    assert disable_res.status_code == 200 and disable_res.json()["enabled"] is False

    audit_res = client.get("/autonomy/audit/history")
    assert audit_res.status_code == 200
    assert isinstance(audit_res.json().get("audit"), list)

    thermal_res = client.get("/api/thermal/state")
    assert thermal_res.status_code == 200

    thermal_pred_res = client.get("/api/thermal/prediction")
    assert thermal_pred_res.status_code == 200

    mem_res = client.get("/training/memory")
    assert mem_res.status_code == 200
    assert "size" in mem_res.json() and "entries" in mem_res.json()


def test_fix_and_security_network_pipeline():
    fix_tweak = client.post(
        "/fix",
        json={"action": "system_tweak", "target": "disk_cleanup", "dry_run": True},
    )
    assert fix_tweak.status_code == 200
    assert fix_tweak.json()["success"] is True

    fix_kill = client.post(
        "/fix",
        json={"action": "kill_process", "pid": os.getpid(), "dry_run": True},
    )
    assert fix_kill.status_code == 200
    assert "success" in fix_kill.json()

    sec_res = client.get("/security/analyze")
    assert sec_res.status_code == 200
    sec_body = sec_res.json()
    assert "risk_score" in sec_body
    assert "network" in sec_body
    assert "total_connections" in sec_body["network"]


def test_desktop_launcher_helpers():
    import desktop_app

    port = desktop_app._pick_port(preferred=0, host="127.0.0.1")
    assert isinstance(port, int) and port > 0

    api = desktop_app.DesktopWindowAPI()
    api.minimize()
    api.toggle_maximize()
    api.close()

