"""Unit tests for process collection engine."""

import unittest
from unittest.mock import patch

from security.process_engine import MAX_PROCESSES, classify_process, get_processes
from security.sec_models import ProcessInfo
from utils.process_sampler import ProcessSample


def _sample(pid: int, name: str, cpu: float, rss: int = 1024 * 1024) -> ProcessSample:
    return ProcessSample(
        pid=pid, name=name, create_time=0.0, cpu_percent=cpu, rss_bytes=rss, memory_percent=0.0,
        read_bytes=0, write_bytes=0, num_threads=1, status="running",
    )


def _collect(samples, paths=None, signatures=None):
    with (
        patch("security.process_engine.sample_processes", return_value=samples),
        patch("security.process_engine._exe_path", side_effect=lambda pid: (paths or {}).get(pid, "")),
        patch("security.process_engine.get_signatures", return_value=signatures or {}),
    ):
        return get_processes()


def _process(name: str, exe_path: str, **overrides) -> ProcessInfo:
    values = {"pid": 1, "name": name, "cpu_percent": 2.0, "ram_mb": 100.0, "exe_path": exe_path, **overrides}
    return classify_process(ProcessInfo(**values))


class TestProcessEngine(unittest.TestCase):
    def test_returns_process_info_objects(self) -> None:
        results = _collect([_sample(10, "alpha.exe", 30.0), _sample(11, "beta.exe", 20.0)])
        self.assertEqual([item.pid for item in results], [10, 11])
        self.assertTrue(all(isinstance(item, ProcessInfo) for item in results))

    def test_skips_idle_pseudo_process(self) -> None:
        self.assertEqual(_collect([_sample(0, "System Idle Process", 0.0)]), [])

    def test_limit_and_sorting(self) -> None:
        results = _collect([_sample(i, f"proc{i}.exe", float(i)) for i in range(1, 80)])
        self.assertEqual(len(results), MAX_PROCESSES)
        self.assertEqual(results[0].pid, 79)

    def test_quiet_impostor_is_still_reported(self) -> None:
        samples = [_sample(i, f"proc{i}.exe", 50.0) for i in range(1, 80)]
        samples.append(_sample(500, "svchost.exe", 0.0))
        results = _collect(samples, paths={500: r"C:\Users\me\AppData\Roaming\svchost.exe"})
        self.assertEqual((results[0].pid, results[0].classification), (500, "masquerading"))

    def test_windows_component_is_judged_by_location(self) -> None:
        for path, expected in [
            (r"C:\Windows\System32\svchost.exe", "known_safe"),
            (r"\\?\C:\WINDOWS\system32\svchost.exe", "known_safe"),
            (r"C:\WindowsFake\svchost.exe", "masquerading"),
            (r"C:\Windows\..\Temp\svchost.exe", "masquerading"),
            ("", "known_safe"),  # path not readable: no evidence either way
        ]:
            with self.subTest(path=path), patch.dict("os.environ", {"SystemRoot": r"C:\Windows"}):
                self.assertEqual(_process("svchost.exe", path).classification, expected)

    def test_known_app_needs_a_good_signature(self) -> None:
        path = r"C:\Users\me\chrome.exe"
        for signature, expected in [
            ("valid", "known_safe"), ("unknown", "known_safe"), ("unsigned", "masquerading"), ("invalid", "masquerading"),
        ]:
            with self.subTest(signature=signature):
                self.assertEqual(_process("chrome.exe", path, signature=signature).classification, expected)

    def test_unsigned_developer_tools_are_accepted(self) -> None:
        self.assertEqual(_process("node.exe", r"C:\nvm\node.exe", signature="unsigned").classification, "known_safe")

    def test_signed_heavy_app_is_not_suspicious(self) -> None:
        self.assertEqual(_process("game.exe", "D:/game.exe", ram_mb=4000.0, signature="valid").classification, "known_safe")
        self.assertEqual(_process("game.exe", "D:/game.exe", ram_mb=4000.0, signature="unsigned").classification, "suspicious")

    def test_classify_known_safe(self) -> None:
        proc = ProcessInfo(
            pid=101,
            name="python.exe",
            cpu_percent=2.0,
            ram_mb=150.0,
            exe_path="C:/Python/python.exe",
        )

        classified = classify_process(proc)
        self.assertEqual(classified.classification, "known_safe")
        self.assertTrue(classified.is_background)
        self.assertFalse(classified.is_idle)

    def test_classify_suspicious_and_idle(self) -> None:
        proc = ProcessInfo(
            pid=202,
            name="random_tool.exe",
            cpu_percent=0.2,
            ram_mb=1500.0,
            exe_path="C:/Temp/random_tool.exe",
        )

        classified = classify_process(proc)
        self.assertEqual(classified.classification, "suspicious")
        self.assertTrue(classified.is_background)
        self.assertTrue(classified.is_idle)


if __name__ == "__main__":
    unittest.main()