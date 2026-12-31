import os
import time

import psutil

from tests.helpers import decoy_process
from utils.process_sampler import ProcessSampler, _RawProcess, sample_processes


def _raw(pid=5, created=1.0, cpu=0.0, name="app.exe"):
    return _RawProcess(pid, name, created, cpu, 1024, 0, 0, 1, "running")


def _sampler(*readings):
    iterator = iter(readings)
    return ProcessSampler(reader=lambda: next(iterator))


def test_matches_psutil_for_this_process():
    mine = next(p for p in sample_processes(max_age=0) if p.pid == os.getpid())
    me = psutil.Process()
    assert mine.name == me.name()
    assert abs(mine.create_time - me.create_time()) < 0.01
    assert mine.rss_bytes > 1024 * 1024 and mine.num_threads >= 1


def test_measures_cpu_and_suspension():
    with decoy_process("while True: pass") as decoy:
        sampler = ProcessSampler()
        busy = next(p for p in sampler.sample() if p.pid == decoy.pid)
        assert busy.cpu_percent > 20 and busy.status == "running"
        decoy.suspend()
        deadline = time.monotonic() + 5  # Windows stops a busy thread at its next time slice
        while time.monotonic() < deadline:
            if next(p for p in sampler.sample(max_age=0) if p.pid == decoy.pid).status == "stopped":
                return
            time.sleep(0.05)
        raise AssertionError("suspended process still reported as running")


def test_reused_pid_does_not_inherit_cpu_time():
    sampler = _sampler([_raw(created=1.0, cpu=1.0)], [_raw(created=2.0, cpu=500.0)])
    assert sampler.sample()[0].cpu_percent == 0.0


def test_idle_process_reports_no_usage():
    sampler = _sampler([_raw(pid=0, cpu=1.0)], [_raw(pid=0, cpu=900.0)])
    assert sampler.sample()[0].cpu_percent == 0.0


def test_recent_sample_is_shared():
    sampler = _sampler([_raw()], [_raw()])  # a third read would raise StopIteration
    assert sampler.sample(max_age=60) == sampler.sample(max_age=60)
