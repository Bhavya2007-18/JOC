"""
Explainable AI (XAI) Engine — Phase 2, JOC Sentinel
---------------------------------------------------
Translates raw anomaly, causal, and predictive metrics into a structured,
human-readable narrative for dashboard display.

Usage:
    xai = XAIEngine()
    explanation = xai.generate(cpu, ram, baseline_data, threat_data, causal_data, pred_data)
"""

from typing import Dict, Any, Optional

def _plain(name: Any) -> str:
    """no_action -> no action"""
    return str(name or "none").replace("_", " ")


class XAIEngine:
    
    def generate(
        self,
        cpu: float,
        ram: float,
        baseline_data: Dict[str, Any],
        threat_data: Dict[str, Any],
        causal_data: Dict[str, Any],
        pred_data: Dict[str, Any]
    ) -> Dict[str, str]:
        """
        Assembles a contextual narrative from the outputs of the other 4 engines.
        """
        # Determine the primary issue domain
        cpu_z = baseline_data.get("cpu_z_score", 0.0)
        ram_z = baseline_data.get("ram_z_score", 0.0)
        
        # Guard against None values during warm-up
        if cpu_z is None: cpu_z = 0.0
        if ram_z is None: ram_z = 0.0
        
        threat_level = threat_data.get("level", "SAFE")
        
        # 1. SUMMARY Generation
        summary = self._generate_summary(cpu, ram, cpu_z, ram_z, baseline_data, threat_level)
        
        # 2. CAUSE Generation
        cause = self._generate_cause(causal_data)
        
        # 3. IMPACT Generation
        impact = self._generate_impact(threat_level, self._breached_metrics(pred_data))
        
        # 4. PREDICTION Generation
        prediction = self._generate_prediction(pred_data, max(abs(cpu_z), abs(ram_z)))
        
        # 5. RECOMMENDED ACTION Generation
        action = self._generate_action(threat_level, causal_data)

        # 6. AUTONOMY CONTEXT (Phase 6)
        autonomy_context = self._generate_autonomy_context()
        
        return {
            "summary": summary,
            "cause": cause,
            "impact": impact,
            "prediction": prediction,
            "recommended_action": action,
            "autonomy_context": autonomy_context
        }

    def _generate_autonomy_context(self) -> str:
        from intelligence.decision_trace import DecisionTraceLog
        recent = DecisionTraceLog.get_instance().get_recent(n=1)
        if not recent:
            return "Autopilot has not made any decisions yet."
            
        trace = recent[0]
        rec_eng = trace.get("engine_recommendation")
        rec_mem = trace.get("memory_recommendation")
        final = trace.get("final_decision")
        reason = trace.get("override_reason")
        
        if reason == "static_only" or reason == "memory_match":
            return f"Autopilot decided: {_plain(final)}."
            
        if "confidence" in reason:
            return f"The rules suggested: {_plain(rec_eng)}. Past results favoured: {_plain(rec_mem)}. Autopilot decided: {_plain(final)}."
            
        return f"Autopilot decided: {_plain(final)} ({_plain(reason)})."

    def _generate_summary(
        self, 
        cpu: float, 
        ram: float, 
        cpu_z: float, 
        ram_z: float, 
        baseline: dict,
        level: str
    ) -> str:
        
        if level == "SAFE":
            return "Everything is within its normal range."
            
        # Describe the metric that rose; mention a drop only when nothing did.
        if max(cpu_z, ram_z) > 0:
            primary = "CPU" if cpu_z >= ram_z else "RAM"
        else:
            primary = "CPU" if cpu_z <= ram_z else "RAM"
        val = cpu if primary == "CPU" else ram
        z = cpu_z if primary == "CPU" else ram_z
        base = baseline.get(f"{primary.lower()}_baseline", 0.0)
        
        if base is None:
            return f"System showing elevated {primary} usage."
            
        if z < 0:
            return f"{primary} usage has dropped to {val:.1f}% — {-z:.1f}σ below the historical {base:.1f}% baseline."

        verb = "surged" if z > 3.0 else "risen"
        return f"{primary} usage has {verb} to {val:.1f}% — {z:.1f}σ above the historical {base:.1f}% baseline."

    def _generate_cause(self, causal_data: dict) -> str:
        root = causal_data.get("root_cause")
        chain = causal_data.get("chain", [])
        
        if not root:
            return "No single app stands out."
            
        spikes = [name for name in ("CPU", "RAM") if f"{name}_SPIKE" in chain]
        effect = f" in {' and '.join(spikes)} use" if spikes else ""
        return f"{root} is the most likely cause of the recent jump{effect}."

    @staticmethod
    def _breached_metrics(pred_data: dict) -> list:
        """Metrics that are already above their critical threshold."""
        return [
            label
            for key, label in (("predicted_cpu", "CPU"), ("predicted_ram", "RAM"))
            if pred_data.get(key, {}).get("time_to_critical_s", -1) == 0
        ]

    def _generate_impact(self, threat_level: str, breached: Optional[list] = None) -> str:
        if threat_level == "CRITICAL":
            return "Your PC is overloaded and may stop responding."
        elif threat_level == "THREAT":
            return "Your PC is likely to feel slow, and apps may stop responding."
        elif threat_level == "SUSPICIOUS":
            return "Background work may be slightly slower than usual."
        if breached:
            return (
                f"{' and '.join(breached)} usage is above the critical threshold. "
                "This is usual for this PC, but little headroom is left."
            )
        return "No effect on your PC."

    def _generate_prediction(self, pred_data: dict, highest_z: float) -> str:
        risk = pred_data.get("risk", "LOW")
        
        # Find which metric is worse based on prediction trends
        c_trend = pred_data.get("predicted_cpu", {}).get("trend", "stable")
        r_trend = pred_data.get("predicted_ram", {}).get("trend", "stable")
        
        breached = self._breached_metrics(pred_data)
        if breached:
            return f"{' and '.join(breached)} usage is above the critical level right now."

        primary_pred = pred_data.get("predicted_cpu", {}) if "rising" in c_trend else pred_data.get("predicted_ram", {})
        if not primary_pred and "predicted_cpu" in pred_data:
            primary_pred = pred_data["predicted_cpu"] # fallback
            
        eta = primary_pred.get("time_to_critical_s", -1)
        trend = primary_pred.get("trend", "stable").replace("_", " ")
        
        if risk == "LOW":
            return "Usage is steady and should stay within safe limits."
            
        res = f"Usage is {trend}."
        if eta > 0:
            res += f" At this rate it reaches the critical level in about {round(eta)} seconds."
            
        return res

    def _generate_action(self, threat_level: str, causal_data: dict) -> str:
        root = causal_data.get("root_cause")
        
        if threat_level == "SAFE":
            return "Nothing to do."
            
        action = []
        if threat_level in ["THREAT", "CRITICAL"]:
            if root:
                action.append(f"Close {root} if you are not using it.")
            else:
                action.append("Close apps you are not using.")
        else: # SUSPICIOUS
            action.append("Keep an eye on it.")
            if root:
                action.append(f"If it continues, lower the priority of {root}.")
                
        return " ".join(action)
