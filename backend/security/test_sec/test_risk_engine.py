"""Unit tests for risk scoring engine."""

import unittest

from security.risk_engine import calculate_risk
from security.sec_models import RiskLevel, ThreatItem, ThreatSeverity


class TestRiskEngine(unittest.TestCase):
    def test_empty_threats_is_low(self) -> None:
        score, level = calculate_risk([])

        self.assertEqual(score, 0)
        self.assertEqual(level, RiskLevel.LOW)

    def _threats(self, count: int) -> list[ThreatItem]:
        return [
            ThreatItem(str(i), "suspicious_process", ThreatSeverity.HIGH, "", "", process_name=f"app{i}.exe")
            for i in range(count)
        ]

    def test_each_affected_process_adds_ten(self) -> None:
        for count, expected in [(1, RiskLevel.LOW), (2, RiskLevel.LOW), (3, RiskLevel.MODERATE), (6, RiskLevel.MODERATE), (7, RiskLevel.HIGH)]:
            with self.subTest(count=count):
                self.assertEqual(calculate_risk(self._threats(count)), (count * 10, expected))

    def test_several_threats_from_one_process_count_once(self) -> None:
        threats = [
            ThreatItem("1", "suspicious_process", ThreatSeverity.HIGH, "", "", process_name="app.exe"),
            ThreatItem("2", "background_suspicious", ThreatSeverity.HIGH, "", "", process_name="app.exe"),
        ]
        self.assertEqual(calculate_risk(threats), (10, RiskLevel.LOW))

    def test_score_clamped_to_100(self) -> None:
        self.assertEqual(calculate_risk(self._threats(15)), (100, RiskLevel.HIGH))

    def test_a_single_impostor_is_high_risk(self) -> None:
        threat = ThreatItem("1", "masquerading_process", ThreatSeverity.HIGH, "", "", process_name="svchost.exe")
        self.assertEqual(calculate_risk([threat]), (70, RiskLevel.HIGH))


if __name__ == "__main__":
    unittest.main()
    