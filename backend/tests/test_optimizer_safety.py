import os
import subprocess

import psutil
import pytest

from services.optimizer import power_mode
from services.optimizer.cleanup import _cleanup_path
from tests.helpers import decoy_process, make_client
from utils.execution_context import ExecutionContext
from utils.process_sampler import ProcessSample

windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows priority classes")
LIVE = ExecutionContext.from_request(dry_run=False)


@windows_only
@pytest.mark.parametrize(
    "mode, expected",
    [
        ("chill", psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else None),
        ("smart", psutil.NORMAL_PRIORITY_CLASS if os.name == "nt" else None),
        ("beast", psutil.ABOVE_NORMAL_PRIORITY_CLASS if os.name == "nt" else None),
    ],
)
def test_mode_sets_the_intended_priority_class(monkeypatch, mode, expected):
    """Regression: every mode used to push processes down to IDLE."""
    with decoy_process("while True: pass") as decoy:
        decoy.nice(psutil.IDLE_PRIORITY_CLASS)
        # Only ever touch the decoy, never the machine's real processes.
        sample = ProcessSample(decoy.pid, "decoy.exe", 0.0, 100.0 * 64, 1, 0.0, 0, 0, 1, "running")
        monkeypatch.setattr(power_mode, "sample_processes", lambda: [sample])

        assert len(power_mode._adjust_process_priorities(mode, LIVE)) == 1
        assert decoy.nice() == expected
        # Already at the target: nothing left to do.
        assert power_mode._adjust_process_priorities(mode, LIVE) == []


def test_dry_run_mode_change_is_not_remembered():
    before = power_mode.get_current_mode()
    other = "chill" if before != "chill" else "smart"
    power_mode.apply_system_mode(other, context=ExecutionContext.from_request(dry_run=True))
    assert power_mode.get_current_mode() == before
    assert power_mode.is_user_selected_mode() is False


def test_omitted_dry_run_does_not_kill():
    with decoy_process() as decoy:
        body = make_client().post("/process/kill", json={"pid": decoy.pid}).json()
        assert body["dry_run"] is True
        assert decoy.is_running()


def test_explicit_live_kill_works():
    with decoy_process() as decoy:
        body = make_client().post("/process/kill", json={"pid": decoy.pid, "dry_run": False}).json()
        assert body["success"] is True and body["dry_run"] is False
        assert not psutil.pid_exists(decoy.pid) or decoy.status() == psutil.STATUS_ZOMBIE


def test_preview_of_impossible_kill_is_not_success():
    body = make_client().post("/process/kill", json={"pid": 999999999, "dry_run": True}).json()
    assert body["success"] is False


@windows_only
def test_temp_cleanup_leaves_recent_files(tmp_path):
    fresh = tmp_path / "fresh.txt"
    fresh.write_text("in use by an installer")
    freed, _ = _cleanup_path(tmp_path, dry_run=False)
    assert freed == 0 and fresh.exists()


def test_temp_cleanup_removes_stale_files(tmp_path, monkeypatch):
    stale = tmp_path / "stale.txt"
    stale.write_text("old")
    monkeypatch.setattr("services.optimizer.cleanup.MIN_TEMP_AGE_SECONDS", 0)
    _cleanup_path(tmp_path, dry_run=True)
    assert stale.exists()
    freed, _ = _cleanup_path(tmp_path, dry_run=False)
    assert freed == 3 and not stale.exists()


@windows_only
def test_temp_cleanup_never_leaves_the_folder_or_breaks_running_apps(tmp_path, monkeypatch):
    monkeypatch.setattr("services.optimizer.cleanup.MIN_TEMP_AGE_SECONDS", 0)
    outside = tmp_path / "outside"
    temp = tmp_path / "temp"
    for folder in (outside, temp / "_MEI123", temp / "leftover"):
        folder.mkdir(parents=True)
        (folder / "file.txt").write_text("data")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(temp / "link"), str(outside)], check=True, capture_output=True)

    _cleanup_path(temp, dry_run=False)

    assert (outside / "file.txt").exists()
    assert (temp / "_MEI123" / "file.txt").exists()
    assert not (temp / "leftover").exists()
