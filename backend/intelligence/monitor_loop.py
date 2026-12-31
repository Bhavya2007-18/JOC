import time
import threading
import json
from collections import deque
from typing import Any, Dict, Optional

from fastapi.encoders import jsonable_encoder

from intelligence.snapshot_provider import collect_snapshot
from intelligence.action_engine import ActionEngine
from intelligence.engine import IntelligenceEngine
from intelligence.config import AUTOPILOT_MODE
from storage.db import log_timeline_event, prune_history, save_snapshot
from utils.logger import get_logger

# Phase 2 Core Engines
from intelligence.baseline_engine import BaselineEngine
from intelligence.threat_engine import ThreatEngine
from intelligence.causal_engine import CausalEngine
from intelligence.predictive_engine import PredictiveEngine
from intelligence.xai_engine import XAIEngine
from intelligence.thermal_engine import ThermalEngine
from intelligence.thermal_predictor import ThermalPredictor

# Phase 7 Pattern Cognition Layer
from intelligence.patterns.abstraction_engine import AbstractionEngine
from intelligence.learning.cross_scenario_engine import CrossScenarioEngine
from intelligence.sensors.etw_adapter import ETWAdapter

# Phase 3 Autonomy Layer
from autonomy.orchestrator import AutonomyOrchestrator
from services.optimizer.power_mode import apply_system_mode, get_current_mode, is_user_selected_mode
from services.optimizer.cleanup import run_cleanup
from training.learning.global_memory import memory as global_memory_store
from training.taxonomy import ScenarioTraits

from state.system_state import get_state
import asyncio

logger = get_logger("monitor")

HISTORY_INTERVAL_SECONDS = 60.0
LEVEL_CONFIRMATIONS = 3
PRUNE_INTERVAL_SECONDS = 3600.0
# Without a real sensor a forecast is a guess and must not trigger protection.
ESTIMATED_RISK_CAP = "WARNING"

class MonitorLoop:
    _instance = None

    def __init__(
        self,
        interval: float = 5,
        engine: Optional[IntelligenceEngine] = None,
        action_engine: Optional[ActionEngine] = None,
        memory_store: Optional[Any] = None,
    ):
        self.interval = interval
        self.engine = engine or IntelligenceEngine()
        self.action_engine = action_engine or ActionEngine()
        self.memory_store = memory_store or global_memory_store
        self.verify_delay_seconds = 2.5
        self.confidence_threshold = 0.6
        self.action_cooldown_seconds = 30.0
        self._action_last_executed: dict[str, float] = {}
        self._recent_action_success = deque(maxlen=3)
        self._thread = None
        self._running = False
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self.latest_snapshot = None
        self.latest_analysis = None
        self._iteration_count = 0
        self._last_history_save = 0.0
        self._last_prune = 0.0
        self._last_threat_level: Optional[str] = None
        self._new_level_count = 0
        self.recent_samples = deque(maxlen=60)  # five minutes, for the dial and the chart
        self._last_mode: Optional[str] = None
        self._injected_intelligence: Dict[str, Any] = {}
        
        # Instantiate Intelligence Layer
        self.baseline_engine = BaselineEngine(window_size=60)
        self.threat_engine = ThreatEngine()
        self.causal_engine = CausalEngine()
        self.predictive_engine = PredictiveEngine(sample_rate_sec=float(self.interval))
        self.xai_engine = XAIEngine()
        self.thermal_engine = ThermalEngine()
        self.thermal_predictor = ThermalPredictor()
        self._last_thermal_mitigation_ts = 0.0
        self._thermal_mitigation_cooldown_s = 20.0
        
        # Phase 7 Engines
        self.abstraction_engine = AbstractionEngine()
        self.cross_scenario_engine = CrossScenarioEngine()
        self.etw_adapter = ETWAdapter()
        
        # Instantiate Autonomy Layer
        self.autonomy_orchestrator = AutonomyOrchestrator()
        
        self.latest_intelligence = {
            "threat": {},
            "prediction": {},
            "explanation": {},
            "baseline": {},
            "pattern": {"pattern_type": "stable", "confidence": 0.0},
            "learning": {},
            "etw_events": [],
            "etw_event_count": 0
        }
        self.latest_autonomy_state = {}
        MonitorLoop._instance = self

    @classmethod
    def get_instance(cls):
        return cls._instance

    def start(self):
        with self._lock:
            if self._running:
                return

            self._running = True
            self._stop_event.clear()
            self._thread = threading.Thread(target=self.run_forever, daemon=True)
            self._thread.start()

    def stop(self):
        with self._lock:
            self._running = False
            self._stop_event.set()

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=self.interval + 1)
        self._thread = None

    def nudge(self):
        """Force an immediate snapshot + analysis cycle (called by simulation engine)."""
        try:
            logger.info("Nudge: forced immediate snapshot")
            snapshot = collect_snapshot()
            save_snapshot(snapshot)
            self.engine.analyze(snapshot)
        except Exception as e:
            logger.error(f"[MonitorLoop Nudge Error] {e}")

    def run(self):
        self.run_forever()

    def run_once(self) -> Dict[str, Any]:
        """Single tick for testing or immediate execution."""
        return self._execute_tick()

    def inject_intelligence(self, payload: Dict[str, Any]) -> None:
        """Override parts of the next tick's intelligence. Autonomy will only simulate."""
        with self._lock:
            self._injected_intelligence.update(payload)

    def _take_injected(self) -> Dict[str, Any]:
        with self._lock:
            injected, self._injected_intelligence = self._injected_intelligence, {}
        return injected

    def _record_history(self, snapshot, threat_data: Dict[str, Any]) -> None:
        """Persist trend data and notable changes. Must never break the tick."""
        try:
            now = time.time()
            # Replaced, not appended to: a request may be reading the old one.
            self.recent_samples = deque(
                [*self.recent_samples, {"timestamp": now, "cpu_percent": snapshot.cpu_percent, "memory_percent": snapshot.memory_percent}],
                maxlen=60,
            )
            if now - self._last_history_save >= HISTORY_INTERVAL_SECONDS:
                save_snapshot(snapshot)
                self._last_history_save = now
            if now - self._last_prune >= PRUNE_INTERVAL_SECONDS:
                prune_history()
                self._last_prune = now

            level = str(threat_data.get("level", "SAFE"))
            self._last_threat_level = self._last_threat_level or level
            # A level has to last before it is worth telling: short spikes are normal.
            self._new_level_count = self._new_level_count + 1 if level != self._last_threat_level else 0
            if self._new_level_count >= LEVEL_CONFIRMATIONS:
                self._last_threat_level = level
                self._new_level_count = 0
                readings = f"processor {snapshot.cpu_percent:.0f}%, memory {snapshot.memory_percent:.0f}%"
                log_timeline_event(
                    "threat",
                    "success" if level == "SAFE" else "warning",
                    "Load is back to normal" if level == "SAFE" else f"The PC is busier than usual ({readings})",
                    {"threat_score": threat_data.get("threat_score"), "cpu": snapshot.cpu_percent, "ram": snapshot.memory_percent, "level": level},
                )

            mode = get_current_mode()
            if self._last_mode is not None and mode != self._last_mode:
                log_timeline_event("mode", "config", f"Mode changed from {self._last_mode.capitalize()} to {mode.capitalize()}")
            self._last_mode = mode
        except Exception as e:
            logger.error(f"[History Error] {e}")

    def run_forever(self):
        while not self._stop_event.is_set():
            started = time.monotonic()
            try:
                self._execute_tick()
            except Exception as e:
                logger.error(f"[MonitorLoop Error] {e}")
            # Keep a steady rhythm: the tick's own duration counts toward the interval.
            self._stop_event.wait(max(0.5, self.interval - (time.monotonic() - started)))

    def _execute_tick(self) -> Dict[str, Any]:
        logger.info("Tick executing")
        try:
            snapshot = collect_snapshot()
            self.latest_snapshot = snapshot

            # Stage 0: Process Data Extraction
            cpu = snapshot.cpu_percent
            ram = snapshot.memory_percent
            processes = [
                {"name": p.name, "pid": p.pid, "cpu_percent": p.cpu_percent, "memory_percent": p.memory_percent} 
                for p in snapshot.top_processes
            ]
            
            # Execute original analysis logic for diagnostic issues
            analysis = self.engine.analyze(snapshot)
            self.latest_analysis = analysis

            # --- Phase 2 Intelligence Pipeline ---
            
            # Stage 1: Baseline
            baseline_data = self.baseline_engine.analyze(cpu, ram)
            cpu_z = baseline_data.get("cpu_z_score")
            ram_z = baseline_data.get("ram_z_score")
            
            # Stage 2: Threat
            threat_data = self.threat_engine.compute(cpu, ram, cpu_z, ram_z)
            
            # Stage 3: Causal
            self.causal_engine.ingest_snapshot(cpu, ram, processes, cpu_z, ram_z)
            causal_data = self.causal_engine.get_root_cause()
            
            # Stage 4: Prediction
            self.predictive_engine.observe(cpu, ram, snapshot.timestamp)
            pred_data = self.predictive_engine.forecast()
            
            # Stage 5: XAI Narrative Generation
            explanation = self.xai_engine.generate(
                cpu, ram, baseline_data, threat_data, causal_data, pred_data
            )

            # Stage 6: Thermal Intelligence
            thermal_data = self.thermal_engine.update(
                cpu_usage=cpu,
                timestamp=snapshot.timestamp,
            )

            thermal_is_estimate = thermal_data.get("confidence") == "low"
            if thermal_data.get("velocity") == "spiking" and not thermal_is_estimate:
                # Hook thermal spikes into causal graph.
                self.causal_engine.emit_event(
                    event_type="THERMAL",
                    node_id="THERMAL_SPIKE",
                    data={
                        "temperature": thermal_data.get("temperature"),
                        "delta_temp": thermal_data.get("delta_temp"),
                        "state": thermal_data.get("state"),
                        "score": thermal_data.get("score"),
                    },
                    link_to=["CPU_SPIKE", "PROCESS_ACTIVITY"],
                )
                # Refresh causal root-cause after thermal event enrichment.
                causal_data = self.causal_engine.get_root_cause()

            # Stage 7: Predictive Thermal Intelligence
            self.thermal_predictor.update(
                temp=float(thermal_data.get("temperature", 0.0)),
                timestamp=float(snapshot.timestamp),
            )
            thermal_prediction = self.thermal_predictor.predict()

            prediction_risk = str(thermal_prediction.get("risk", "SAFE")).upper()
            if thermal_is_estimate and prediction_risk in {"HIGH", "CRITICAL"}:
                prediction_risk = ESTIMATED_RISK_CAP
                thermal_prediction["risk"] = prediction_risk
            if prediction_risk in {"HIGH", "CRITICAL"}:
                event_payload = {
                    "event": "THERMAL_PREDICTION_ALERT",
                    "predicted_temp": thermal_prediction.get("predicted_temp"),
                    "risk": prediction_risk,
                    "time_to_critical": thermal_prediction.get("time_to_critical"),
                }
                logger.warning("THERMAL_PREDICTION_ALERT %s", json.dumps(event_payload))
                self.causal_engine.emit_event(
                    event_type="THERMAL",
                    node_id="THERMAL_RISK_FORECAST",
                    data=event_payload,
                    link_to=["CPU_SPIKE", "THERMAL_SPIKE"],
                )
                causal_data = self.causal_engine.get_root_cause()

            # Lightweight pre-emptive mitigation controls.
            now = time.time()
            should_mitigate = prediction_risk in {"HIGH", "CRITICAL"}
            mitigation_cooldown_passed = (
                now - self._last_thermal_mitigation_ts
            ) >= self._thermal_mitigation_cooldown_s
            mitigation_result = None
            if should_mitigate and mitigation_cooldown_passed:
                # Safe pre-emptive action: dry-run cleanup + signal to defer heavy ops.
                mitigation_result = run_cleanup(dry_run=True)
                self._last_thermal_mitigation_ts = now
            
            # Stage 8: Pattern Intelligence (Phase 7)
            pattern = {"pattern_type": "stable", "confidence": 0.0}
            learning_data = {}
            try:
                pattern = self.abstraction_engine.classify(
                    cpu=cpu,
                    ram=ram,
                    baseline_data=baseline_data,
                    pred_data=pred_data
                )
                learning_data = self.cross_scenario_engine.update(
                    pattern=pattern,
                    current_threat_score=threat_data.get("threat_score", 0.0)
                )
                logger.debug(
                    f"[Pattern] type={pattern['pattern_type']} resource={pattern['resource']} "
                    f"confidence={pattern['confidence']:.2f} rec={learning_data.get('recommended_response')}"
                )
            except Exception as e:
                logger.error(f"[Stage 8 Pattern Error] {e}")

            # Stage 9: ETW Deep Telemetry (Phase 7)
            etw_events = []
            try:
                etw_events = self.etw_adapter.poll()
                # Auto-link high-activity ETW process events into causal graph
                for evt in etw_events:
                    if evt["type"] == "process_start":
                        self.causal_engine.emit_event(
                            event_type="PROCESS_EVENT",
                            node_id=evt["name"],
                            data={"pid": evt["pid"], "etw_source": True, "timestamp": evt["timestamp"]},
                            link_to=["CPU_SPIKE", "RAM_SPIKE"]
                        )
            except Exception as e:
                logger.error(f"[Stage 9 ETW Error] {e}")

            # Compile Unified Intelligence Object
            # Convert issues to dicts for easier consumption if needed, 
            # though DecisionEngine can handle objects too.
            issue_dicts = []
            for issue in getattr(analysis, "issues", []):
                issue_dicts.append({
                    "id": getattr(issue, "id", "unknown"),
                    "category": getattr(issue, "category", "system"),
                    "severity": str(getattr(issue, "severity", "moderate")).lower(),
                    "title": getattr(issue, "title", ""),
                    "evidence": getattr(issue, "evidence", {}),
                })

            self.latest_intelligence = {
                "threat": threat_data,
                "prediction": pred_data,
                "explanation": explanation,
                "baseline": baseline_data,
                "causal_graph": causal_data,
                "thermal": thermal_data,
                "thermal_prediction": thermal_prediction,
                "thermal_controls": {
                    "delay_heavy_operations": should_mitigate,
                    "preemptive_mitigation_applied": bool(mitigation_result),
                },
                "pattern": pattern,
                "learning": learning_data,
                "etw_events": etw_events,
                "etw_event_count": len(etw_events),
                "issues": issue_dicts,
                "diagnostic_report": jsonable_encoder(analysis),
            }
            
            self._record_history(snapshot, threat_data)

            # Phase 3: Autonomy Loop
            injected = self._take_injected()
            self.latest_intelligence.update(injected)
            autonomy_result = self.autonomy_orchestrator.tick(
                self.latest_intelligence, force_dry_run=bool(injected)
            )
            self.latest_autonomy_state = autonomy_result
            
            # Periodic System Mode Enforcement (every 10 ticks / approx 50s).
            # Only re-applies a mode the user explicitly chose; the default mode
            # must never change power plans or priorities on its own.
            self._iteration_count += 1
            if self._iteration_count % 10 == 0 and is_user_selected_mode():
                current_mode = get_current_mode()
                predicted_risk = str(
                    thermal_prediction.get("risk", "SAFE")
                ).upper()
                if predicted_risk == "CRITICAL" and current_mode == "beast":
                    logger.warning(
                        "Preemptive thermal guard: blocking BEAST due to CRITICAL forecast"
                    )
                    current_mode = "smart"
                elif predicted_risk == "HIGH" and current_mode == "beast":
                    logger.info(
                        "Preemptive thermal mitigation: reducing BEAST to SMART on HIGH forecast"
                    )
                    current_mode = "smart"

                logger.info(f"Enforcing system mode policy: {current_mode.upper()}")
                
                # Need ExecutionContext here
                from utils.execution_context import ExecutionContext
                ctx = ExecutionContext.from_request(dry_run=False, mode="thermal_policy")
                apply_system_mode(current_mode, context=ctx, thermal_data=thermal_data)
            
            # Broadcast Threat Score to SystemState directly
            try:
                # Async task wrapper since monitor is running loop in separate thread
                loop = asyncio.get_event_loop()
                if loop.is_running():
                     asyncio.run_coroutine_threadsafe(
                         get_state().update({"threat_level": threat_data["threat_score"]}),
                         loop
                     )
            except RuntimeError:
                # No loop, ignore
                pass

            return self.latest_intelligence
        except Exception as e:
            logger.error(f"[MonitorLoop Exception] {e}")
            return self.latest_intelligence
