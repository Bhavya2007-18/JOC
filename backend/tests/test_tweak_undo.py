"""Every reversible tweak must put back exactly what it changed.

These run live but only against decoys: process lists, the power plan and the
registry location are replaced, so the machine running the tests is untouched.
"""

import os
import uuid

import psutil
import pytest

from intelligence.tweaks import basic_tweaks, diagnostic_tweaks, restore
from intelligence.tweaks.context import ExecutionContext
from intelligence.tweaks.registry import get_tweak
from tests.helpers import decoy_process
from utils.process_sampler import ProcessSample

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows only")

NORMAL = getattr(psutil, "NORMAL_PRIORITY_CLASS", 0)
BELOW = getattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS", 0)
IDLE = getattr(psutil, "IDLE_PRIORITY_CLASS", 0)
HIGH = getattr(psutil, "HIGH_PRIORITY_CLASS", 0)


@pytest.fixture(autouse=True)
def power_plan(monkeypatch):
    """Fake power plan; starts on a custom plan that is not Balanced."""
    state = {"active": "11111111-2222-3333-4444-555555555555"}

    def activate(guid):
        state["active"] = guid
        return True

    monkeypatch.setattr(basic_tweaks, "get_active_power_guid", lambda: state["active"])
    monkeypatch.setattr(basic_tweaks, "set_power_plan", activate)
    monkeypatch.setattr(basic_tweaks, "_is_admin", lambda: False)
    return state


@pytest.fixture
def only(monkeypatch):
    """Make the tweaks see only the given processes, under the given names."""

    def install(foreground=None, cpu=0.0, **named):
        def process_iter(attrs=None):
            for name, proc in named.items():
                try:
                    memory = proc.memory_info()
                except psutil.NoSuchProcess:
                    continue  # like the real process_iter: closed processes are not listed
                proc.info = {"pid": proc.pid, "name": f"{name}.exe", "memory_info": memory}
                yield proc

        samples = [
            ProcessSample(proc.pid, f"{name}.exe", 0.0, cpu, 1, 0.0, 0, 0, 1, "running") for name, proc in named.items()
        ]
        for module in (basic_tweaks, diagnostic_tweaks):
            monkeypatch.setattr(module.psutil, "process_iter", process_iter)
            monkeypatch.setattr(module, "get_foreground_pid", lambda: foreground.pid if foreground else None)
        monkeypatch.setattr(basic_tweaks, "sample_processes", lambda: samples)

    return install


def apply(name):
    result = get_tweak(name).apply(ExecutionContext.from_request(dry_run=False))
    assert result["status"] == "success", result
    return result


def undo(name, result):
    context = ExecutionContext.from_request(dry_run=False, mode="revert")
    context.snapshot = {"original_result": {"effects": {"raw": result["effects"]}}}
    reverted = get_tweak(name).revert(context)
    assert reverted["status"] == "success" and not reverted.get("failed"), reverted
    return reverted


def test_combat_mode_boosts_foreground_and_restores_everything(only, power_plan):
    before = power_plan["active"]
    with decoy_process() as game, decoy_process() as other, decoy_process() as quiet, decoy_process() as spotify:
        quiet.nice(IDLE)
        only(foreground=game, other=other, game=game, quiet=quiet, spotify=spotify)

        result = apply("gaming_boost")
        assert (game.nice(), other.nice(), quiet.nice()) == (HIGH, BELOW, IDLE)
        spotify.wait(timeout=5)  # raises if it was not closed
        assert power_plan["active"] != before

        reverted = undo("gaming_boost", result)
        assert (game.nice(), other.nice(), quiet.nice()) == (NORMAL, NORMAL, IDLE)
        assert power_plan["active"] == before
        assert reverted["effects"]["not_reopened"]


def test_battery_saver_restores_priority_and_plan(only, power_plan):
    before = power_plan["active"]
    with decoy_process() as discord:
        only(discord=discord)
        result = apply("battery_saver")
        assert discord.nice() == IDLE and power_plan["active"] != before
        undo("battery_saver", result)
        assert discord.nice() == NORMAL and power_plan["active"] == before


def test_battery_saver_only_restarts_update_service_it_stopped(only, monkeypatch):
    calls = []
    monkeypatch.setattr(basic_tweaks, "_is_admin", lambda: True)
    monkeypatch.setattr(basic_tweaks, "_is_service_running", lambda name: False)
    monkeypatch.setattr(basic_tweaks.subprocess, "run", lambda args, **kwargs: calls.append(args))
    only()
    undo("battery_saver", apply("battery_saver"))
    assert calls == []


def test_performance_boost_spares_foreground_and_restores(only):
    with decoy_process() as busy, decoy_process() as active:
        only(foreground=active, cpu=80.0, busy=busy, active=active)
        result = apply("performance_boost")
        assert (busy.nice(), active.nice()) == (BELOW, NORMAL)
        undo("performance_boost", result)
        assert busy.nice() == NORMAL


def test_optimize_services_restores(only):
    with decoy_process("x = bytearray(120 * 1024 * 1024); import time; print(flush=True); time.sleep(60)") as worker:
        while worker.memory_info().rss < 100 * 1024 * 1024:
            pass
        only(worker=worker)
        result = apply("optimize_services")
        assert worker.nice() == BELOW
        undo("optimize_services", result)
        assert worker.nice() == NORMAL


def test_restore_ignores_reused_pid_and_accepts_old_records():
    with decoy_process() as decoy:
        decoy.nice(IDLE)
        reused = {str(decoy.pid): {"nice": int(HIGH), "create_time": decoy.create_time() - 1000}}
        assert restore.restore_priorities(reused) == (0, [])
        assert decoy.nice() == IDLE
        assert restore.restore_priorities({str(decoy.pid): int(NORMAL), "999999999": int(NORMAL)}) == (1, [])
        assert decoy.nice() == NORMAL


@pytest.fixture
def registry():
    """A throwaway HKCU key; the real settings are never opened."""
    import winreg

    path = rf"Software\JOC_TEST_{uuid.uuid4().hex}"
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, path).Close()
    yield path
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


def _values(path):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
        return {name: (value, kind) for name, value, kind in (winreg.EnumValue(key, i) for i in range(winreg.QueryInfoKey(key)[1]))}


def _set(path, name, value, kind):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, kind, value)


@pytest.mark.parametrize("original", [None, 0, 3])
def test_visual_effects_restores_original_or_unset(registry, monkeypatch, original):
    import winreg

    tweak = get_tweak("reduce_visual_effects")
    monkeypatch.setattr(type(tweak), "_REG_PATH", registry)
    if original is not None:
        _set(registry, "VisualFXSetting", original, winreg.REG_DWORD)
    before = _values(registry)

    result = apply("reduce_visual_effects")
    assert _values(registry)["VisualFXSetting"][0] == 2
    undo("reduce_visual_effects", result)
    assert _values(registry) == before


def test_startup_apps_keep_value_type(registry, monkeypatch):
    import winreg

    tweak = get_tweak("disable_startup_apps")
    monkeypatch.setattr(type(tweak), "_RUN_KEY", registry)
    _set(registry, "Plain", r"C:\app.exe", winreg.REG_SZ)
    _set(registry, "Expand", r"%LOCALAPPDATA%\app.exe", winreg.REG_EXPAND_SZ)
    _set(registry, "SecurityHealth", "keep", winreg.REG_SZ)
    before = _values(registry)

    result = apply("disable_startup_apps")
    assert set(_values(registry)) == {"SecurityHealth"}
    undo("disable_startup_apps", result)
    assert _values(registry) == before
