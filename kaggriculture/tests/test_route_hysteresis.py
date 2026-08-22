import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import main


def _features(candidate, _tasks, _taken, _unit_index, _targets):
    return (float(candidate[0]),) + (0.0,) * 18


def _case(priority=2, old_priority=2, new_distance=3):
    tasks = [
        (old_priority, 3, 0, ("WATER", None)),
        (priority, 0, 3, ("WATER", None)),
    ]
    candidates = [
        (0, old_priority, 3, 0, ("WATER", None), 2, 2, None, (2, 0)),
        (1, priority, 0, 3, ("WATER", None), new_distance, new_distance, None, (2, 0)),
    ]
    return tasks, candidates


def _enable(monkeypatch, alpha=1.0):
    monkeypatch.setattr(main, "ROUTE_RL_TRAIN", False)
    monkeypatch.setattr(main, "ROUTE_SUNK_HYSTERESIS", True)
    monkeypatch.setattr(main, "ROUTE_SUNK_ALPHA", alpha)
    monkeypatch.setattr(main, "ROUTE_RL_WEIGHTS", (1.0, 0.5, 0.5) + (0.0,) * 16)
    monkeypatch.setattr(main, "_route_rl_features", _features)
    main._route_progress.clear()
    main._route_progress[0] = {
        "step": 9,
        "units": {0: {"target": (3, 0), "initial_distance": 3, "step": 9}},
    }


def test_sunk_walk_keeps_comparable_old_target(monkeypatch):
    _enable(monkeypatch)
    tasks, candidates = _case()
    selected = main._route_rl_choice(0, 10, candidates, tasks, set(), 0, {0: (3, 0)})
    assert selected == 0
    assert main._route_progress[0]["units"][0]["initial_distance"] == 3


def test_sunk_walk_switches_when_score_gap_clears_threshold(monkeypatch):
    _enable(monkeypatch, alpha=0.5)
    tasks, candidates = _case()
    selected = main._route_rl_choice(0, 10, candidates, tasks, set(), 0, {0: (3, 0)})
    assert selected == 1
    assert main._route_progress[0]["units"][0]["initial_distance"] == 3


def test_sunk_walk_does_not_override_priority_zero(monkeypatch):
    _enable(monkeypatch, alpha=10.0)
    tasks, candidates = _case(priority=0, old_priority=0)
    selected = main._route_rl_choice(0, 10, candidates, tasks, set(), 0, {0: (3, 0)})
    assert selected == 1


def test_sunk_walk_requires_equal_priority(monkeypatch):
    _enable(monkeypatch, alpha=10.0)
    tasks, candidates = _case(priority=2, old_priority=5)
    selected = main._route_rl_choice(0, 10, candidates, tasks, set(), 0, {0: (3, 0)})
    assert selected == 1


def test_sunk_walk_does_not_cross_day_boundary(monkeypatch):
    _enable(monkeypatch, alpha=10.0)
    main._route_progress[0]["step"] = 23
    main._route_progress[0]["units"][0]["step"] = 23
    tasks, candidates = _case()
    selected = main._route_rl_choice(0, 24, candidates, tasks, set(), 0, {0: (3, 0)})
    assert selected == 1


def test_sunk_walk_disabled_is_frozen(monkeypatch):
    _enable(monkeypatch, alpha=10.0)
    monkeypatch.setattr(main, "ROUTE_SUNK_HYSTERESIS", False)
    tasks, candidates = _case()
    selected = main._route_rl_choice(0, 10, candidates, tasks, set(), 0, {0: (3, 0)})
    assert selected == 1
