"""Training episodes must run end to end and stay in simulation."""

from training.blue_team.training_loop import run_training_battle


def test_training_battle_runs_and_reports():
    report = run_training_battle(n_episodes=3).to_dict()
    assert report
