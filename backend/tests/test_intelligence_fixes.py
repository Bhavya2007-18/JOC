import json
import os
import time

import psutil
import pytest

from autonomy.decision_engine import DecisionEngine
from autonomy.learning_engine import LearningEngine
from intelligence import action_store
from intelligence.action_store import ActionStore
from intelligence.baseline_engine import BaselineEngine
from intelligence.causal_engine import CausalEngine
from intelligence.models import ActionRecord, ActionType
from intelligence.monitor_loop import LEVEL_CONFIRMATIONS, MonitorLoop
from intelligence.patterns.abstraction_engine import AbstractionEngine
from intelligence.snapshot_provider import collect_snapshot
from intelligence.thermal_adapters import BaseThermalAdapter, SyntheticAdapter, ThermalAdapterManager
from intelligence.threat_engine import ThreatEngine
from intelligence.utils.anomaly import is_anomaly
from intelligence.xai_engine import XAIEngine
from services.optimizer import power_mode
from storage import db
from tests.helpers import make_client


# --- autonomy -----------------------------------------------------------------


@pytest.mark.parametrize("threat", [40, 60, 80, 95])
@pytest.mark.parametrize("category", ["cpu", "memory", "disk", "thermal"])
def test_clear_problem_reaches_execution_confidence(category, threat):
    issue = {"id": "X", "category": category, "severity": "high", "evidence": {}}
    decision = DecisionEngine().decide({"issues": [issue], "threat": {"threat_score": threat}})
    assert decision["action"] in {"throttle_process", "clear_cache"}
    assert decision["confidence"] >= 0.6


def test_quiet_system_does_nothing():
    decision = DecisionEngine().decide({"issues": [], "threat": {"threat_score": 5}})
    assert decision["action"] == "no_action"


def test_learning_uses_context_and_resets(tmp_path):
    engine = LearningEngine()
    calm, busy = {"cpu": 10.0, "ram": 10.0}, {"cpu": 95.0, "ram": 90.0}
    engine.record_outcome("clear_cache", {"result": "success", "impact_reduction": 80.0}, busy)
    engine.record_outcome("clear_cache", {"result": "failure", "impact_reduction": -80.0}, calm)
    assert engine.get_weights(busy)["clear_cache"] > engine.get_weights(calm)["clear_cache"]

    engine.reset()
    assert set(engine.get_weights(busy).values()) == {1.0}


def test_injected_intelligence_is_used_once_and_only_simulated(monkeypatch):
    monitor = MonitorLoop()
    seen = []
    monkeypatch.setattr(
        monitor.autonomy_orchestrator, "tick",
        lambda intelligence, force_dry_run=False: seen.append((intelligence["threat"], force_dry_run)) or {},
    )
    monitor.inject_intelligence({"threat": {"threat_score": 99}})
    monitor.run_once()
    monitor.run_once()
    assert seen[0] == ({"threat_score": 99}, True)
    assert seen[1][0] != {"threat_score": 99} and seen[1][1] is False


# --- temperature --------------------------------------------------------------


class _Sensor(BaseThermalAdapter):
    def __init__(self, cpu=None, gpu=None):
        self.cpu, self.gpu = cpu, gpu

    def is_available(self):
        return True

    def get_cpu_temp(self):
        return self.cpu

    def get_gpu_temp(self):
        return self.gpu


def _manager(*adapters):
    manager = ThermalAdapterManager()
    manager.adapters = [*adapters, SyntheticAdapter()]
    return manager


def test_gpu_reading_survives_estimated_cpu():
    cpu, gpu, source, confidence = _manager(_Sensor(gpu=61.0)).get_best_temp(50.0)
    assert (cpu, gpu, source, confidence) == (65.0, 61.0, "SyntheticAdapter", "low")


def test_real_cpu_sensor_wins():
    assert _manager(_Sensor(cpu=72.0), _Sensor(gpu=61.0)).get_best_temp(50.0) == (72.0, 61.0, "_Sensor", "high")


@pytest.mark.parametrize("confidence, applied", [("low", False), ("high", True)])
def test_only_real_overheating_overrides_mode(confidence, applied):
    thermal = {"temperature": 95, "state": "CRITICAL", "is_critical": True, "velocity": "stable", "confidence": confidence}
    context = power_mode.ExecutionContext.from_request(dry_run=True)
    assert power_mode.apply_system_mode("beast", context=context, thermal_data=thermal)["thermal_guard_applied"] is applied


# --- history ------------------------------------------------------------------


def _record(action_id):
    return ActionRecord(action_id, ActionType.SYSTEM_TWEAK, "t", time.time(), "success", False, {}, {})


def test_stores_share_one_history(monkeypatch):
    first, second = ActionStore(), ActionStore()
    first.add_action(_record("a"))
    second.add_action(_record("b"))
    assert first.get_action_by_id("b") and second.get_action_by_id("a")
    saved = {item["action_id"] for item in json.loads(first._file_path.read_text(encoding="utf-8"))}
    assert {"a", "b"} <= saved

    monkeypatch.setattr(action_store, "MAX_STORED_ACTIONS", 3)
    for i in range(5):
        first.add_action(_record(f"n{i}"))
    assert [a.action_id for a in second.get_all_actions()] == ["n2", "n3", "n4"]


def test_actions_and_threat_changes_reach_the_timeline():
    ActionStore().add_action(_record("timeline"))
    assert any(e["event_type"] == "action" for e in db.get_timeline_events())

    monitor = MonitorLoop()
    snapshot = collect_snapshot()
    monitor._record_history(snapshot, {"level": "SAFE"})
    for _ in range(LEVEL_CONFIRMATIONS):
        monitor._record_history(snapshot, {"level": "THREAT", "threat_score": 80})
    assert "busier than usual" in db.get_timeline_events(1)[0]["message"]


def test_snapshots_are_saved_structured_and_pruned():
    snapshot = collect_snapshot()
    db.save_snapshot(snapshot)
    stored = db.load_recent_snapshots(1)[0]
    assert stored["top_processes"][0]["name"] and "services" not in stored
    db.prune_history(now=time.time() + 8 * 86400)
    assert db.load_recent_snapshots() == []


# --- wording ------------------------------------------------------------------


def test_report_does_not_contradict_itself():
    breached = {"predicted_ram": {"trend": "stable", "time_to_critical_s": 0}, "risk": "CRITICAL"}
    text = XAIEngine().generate(10, 92, {}, {"level": "SAFE"}, {}, breached)
    assert "No effect" not in text["impact"]
    assert text["impact"].startswith("RAM usage is above") and text["prediction"].startswith("RAM usage is above")


@pytest.mark.parametrize("ram, z, expected", [(91.4, -1.6, "dropped to 91.4%"), (96.0, 1.6, "risen to 96.0%")])
def test_summary_says_which_way_usage_moved(ram, z, expected):
    baseline = {"ram_z_score": z, "ram_baseline": 92.8}
    summary = XAIEngine().generate(10, ram, baseline, {"level": "SUSPICIOUS"}, {}, {})["summary"]
    assert expected in summary
    assert ("below" if z < 0 else "above") + " the historical 92.8%" in summary


def _peak_threat(before, after):
    baseline, threat, causal = BaselineEngine(window_size=60), ThreatEngine(), CausalEngine()
    process = {"name": "app.exe", "cpu_percent": 20, "memory_percent": 10}
    peak = 0
    for tick in range(70):
        cpu, ram = before if tick < 60 else after
        cpu, ram = cpu + tick % 3, ram + tick % 2
        report = baseline.analyze(cpu, ram)
        z_scores = report["cpu_z_score"], report["ram_z_score"]
        peak = max(peak, threat.compute(cpu, ram, *z_scores)["threat_score"])
        causal.ingest_snapshot(cpu, ram, [process], *z_scores)
    return peak, causal.get_root_cause().get("root_cause")


def test_falling_usage_is_not_a_threat_but_rising_usage_is():
    busy, idle = (70, 90), (15, 62)
    dropped, blamed = _peak_threat(busy, idle)
    assert dropped < 25 and blamed is None
    rose, blamed = _peak_threat(idle, busy)
    assert rose >= 25 and blamed == "app.exe"


def test_only_unusually_high_usage_is_an_anomaly():
    assert is_anomaly(2.5) and not is_anomaly(-2.5)


@pytest.mark.parametrize("z, expected", [(3.0, "burst"), (-3.0, "stable")])
def test_pattern_burst_needs_a_rise(z, expected):
    engine = AbstractionEngine()
    engine.classify(50, 50, {"cpu_z_score": 0.1, "ram_z_score": 0.1, "window_fill": 1.0}, {})
    assert engine.classify(50, 50, {"cpu_z_score": z, "ram_z_score": 0.1, "window_fill": 1.0}, {})["pattern_type"] == expected


def test_summary_names_the_metric_that_rose():
    baseline = {"cpu_z_score": -3.0, "cpu_baseline": 50.0, "ram_z_score": 2.2, "ram_baseline": 70.0}
    summary = XAIEngine().generate(10, 85, baseline, {"level": "SUSPICIOUS"}, {}, {})["summary"]
    assert summary.startswith("RAM usage has risen")


def test_antivirus_is_never_offered_for_closing():
    from intelligence.engine import IntelligenceEngine
    from services.optimizer.process_manager import is_protected

    snapshot = collect_snapshot()
    snapshot.memory_percent = 95.0
    for process in snapshot.top_processes:
        process.name = "MsMpEng.exe"
    report = IntelligenceEngine().analyze(snapshot)
    issue = next(item for item in report.issues if item.id == "HIGH_MEMORY")
    assert issue.best_action["action_type"] != "kill_process"
    assert "MsMpEng" not in issue.suggestion
    assert is_protected(4242, "MsMpEng.exe")


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_disk_usage_is_the_windows_drive():
    expected = psutil.disk_usage(os.environ["SystemDrive"] + "\\").percent
    assert abs(collect_snapshot().disk_percent - expected) < 1


# --- API ----------------------------------------------------------------------


def test_revert_reports_the_real_outcome(monkeypatch):
    from api import action

    def revert(outcome):
        monkeypatch.setattr(action.engine, "revert_action", lambda _: outcome)
        return make_client().post("/action/revert", json={"action_id": "x"})

    assert revert({"error": "Action not found: x"}).status_code == 400
    failed = revert({"result": {"status": "failed", "message": "nope"}, "action_id": "y"})
    assert failed.status_code == 500 and failed.json()["detail"] == "nope"
    assert revert({"result": {"status": "success", "message": "done"}, "action_id": "y"}).json()["message"] == "done"
    assert "could not be restored" in revert({"result": {"status": "partial", "message": "done."}, "action_id": "y"}).json()["message"]
