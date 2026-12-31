"""Behaviour the redesigned UI depends on."""
import time
from types import SimpleNamespace

import pytest


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    from storage import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "snapshots.db")
    db.init_db()
    return tmp_path


def _reading(timestamp, cpu=10.0, memory=50.0):
    return SimpleNamespace(timestamp=timestamp, cpu_percent=cpu, memory_percent=memory, process_count=1)


def test_usage_history_is_averaged_and_limited(data_dir):
    from storage import db

    now = time.time()
    for minute in range(600):
        db.save_snapshot(_reading(now - 1 - minute * 60, cpu=20.0))
    points = db.load_usage(now - 24 * 3600, max_points=100)
    assert 0 < len(points) <= 101
    assert points == sorted(points, key=lambda point: point["timestamp"])
    assert {round(point["cpu_percent"]) for point in points} == {20}


def test_short_spikes_are_not_reported_but_lasting_ones_are(data_dir, monkeypatch):
    import intelligence.monitor_loop as loop
    from storage import db

    monitor = loop.MonitorLoop()

    def tick(level):
        monitor._record_history(_reading(time.time()), {"level": level, "threat_score": 30})

    for level in ("SAFE", "SUSPICIOUS", "SAFE", "SUSPICIOUS", "SAFE"):
        tick(level)
    assert db.get_timeline_events() == []
    for _ in range(loop.LEVEL_CONFIRMATIONS):
        tick("SUSPICIOUS")
    assert [event["severity"] for event in db.get_timeline_events()] == ["warning"]
    assert len(monitor.recent_samples) == 5 + loop.LEVEL_CONFIRMATIONS


def test_memory_is_counted_per_app_without_windows_itself():
    from intelligence.snapshot_provider import _usage_by_app

    def sample(name, percent):
        return SimpleNamespace(name=name, memory_percent=percent)

    apps = _usage_by_app([sample("chrome.exe", 4), sample("MsMpEng.exe", 9), sample("game.exe", 6), sample("chrome.exe", 4)], "memory_percent")
    assert apps[0] == {"name": "chrome.exe", "processes": 2, "memory_percent": 8}
    assert [app["name"] for app in apps] == ["chrome.exe", "game.exe"]


def test_a_preview_is_not_stored_as_a_change(monkeypatch):
    from intelligence.fixer import FixEngine

    fixer = FixEngine()
    stored = []
    monkeypatch.setattr(fixer, "store", SimpleNamespace(add_action=stored.append))
    result = fixer.execute_tweak("reduce_visual_effects", dry_run=True)
    assert result["action_id"]
    assert stored == []


def test_stress_test_uses_the_chosen_length_and_reads_during_the_load(monkeypatch):
    import services.orchestration.integrity_engine as ie
    from models.simulation_models import SimulationRunRequest

    readings = []
    engine = ie.IntegrityEngine()

    class Load:
        correlation_id = "c"

        def __init__(self, parameters, **_):
            self.parameters = parameters
            used.update(parameters)

        def metadata(self):
            return {"type": "cpu_spike"}

        def setup(self):
            pass

        def execute(self):
            readings.append("load")
            time.sleep(2.2)
            readings.append("done")
            return {}

        def cleanup(self):
            pass

    used = {}
    monkeypatch.setattr(ie, "BASELINE_SECONDS", 0.1)
    monkeypatch.setattr(ie, "CpuSpikeSimulation", Load)
    monkeypatch.setattr(ie, "append_log_entry", lambda **_: readings.append("reading"))
    monkeypatch.setattr(engine.bridge, "fetch_intelligence_outputs", lambda window_seconds: {
        "anomalies": [{"type": "cpu_spike"}] if "load" in readings else [],
        "decisions": [{"decision": "Lower priority", "reason": "cpu"}],
        "anomaly_detected_at": time.time(), "decision_made_at": time.time(),
    })
    monkeypatch.setattr(engine.feedback_loop, "process_simulation_result", lambda **_: 1 / 0)
    monkeypatch.setattr(engine, "_log_event", lambda **_: None)
    report = engine.run(SimulationRunRequest(simulation_type="cpu_spike", difficulty="easy", observation_window_seconds=1)).report
    assert used["duration"] == 6
    assert "reading" in readings[readings.index("load"):readings.index("done")]
    assert report.evaluation.verdict.value == "effective"
    assert report.metrics.detection_delay < 2.2


def test_window_shows_the_reason_when_the_server_does_not_start():
    from desktop_app import _load_app

    shown = []

    def broken():
        raise RuntimeError("port <blocked>")

    _load_app(SimpleNamespace(load_html=shown.append, load_url=shown.append), broken)
    assert "could not start" in shown[0] and "port &lt;blocked&gt;" in shown[0]


def test_no_points_for_speed_when_nothing_was_noticed():
    from core.config import ValidationConfig
    from services.blue_team import ScoringEngine

    score = ScoringEngine(ValidationConfig()).score({"detection_presence": False}, response_time=1.0, detection_delay=1.0)
    assert score["total_score"] == 0 and score["verdict"] == "failed"


def test_autopilot_says_when_it_only_practises(monkeypatch):
    import api.autonomy_routes as routes

    orchestrator = SimpleNamespace(enabled=True, get_health=dict)
    monkeypatch.setattr(routes, "_get_monitor", lambda: SimpleNamespace(autonomy_orchestrator=orchestrator, latest_autonomy_state={}))
    assert routes.get_autonomy_status()["practice"] is True  # conftest sets JOC_DRY_RUN
