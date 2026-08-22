import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import main


def _candidate(index, x, y, priority=2):
    return (
        index, priority, x, y, ("WATER", None), 6, 6, None, (2, 0)
    )


def _case():
    tasks = [
        (2, 6, 0, ("WATER", None)),
        (2, 0, 4, ("WATER", None)),
    ]
    assignments = [
        {
            "unit": 0,
            "position": (0, 0),
            "carried": {},
            "candidate": _candidate(0, 6, 0),
        },
        {
            "unit": 1,
            "position": (6, 4),
            "carried": {},
            "candidate": _candidate(1, 0, 4),
        },
    ]
    return tasks, assignments


def test_route_pair_swap_updates_two_actions_and_targets(monkeypatch):
    monkeypatch.setattr(main, "_route_score", lambda *_args: 0.0)
    tasks, assignments = _case()
    taken = {0, 1}
    targets = {0: (6, 0), 1: (0, 4)}
    ops = [["EAST"], ["WEST"]]
    changed = main._apply_route_pair_swap(
        assignments, tasks, taken, {}, targets, {}, {}, ops
    )
    assert changed
    assert ops == [["SOUTH"], ["NORTH"]]
    assert targets == {0: (0, 4), 1: (6, 0)}
    assert taken == {0, 1}


def test_route_pair_swap_rejects_priority_zero(monkeypatch):
    monkeypatch.setattr(main, "_route_score", lambda *_args: 0.0)
    tasks, assignments = _case()
    tasks = [(0, x, y, task) for _priority, x, y, task in tasks]
    for assignment in assignments:
        candidate = assignment["candidate"]
        assignment["candidate"] = (
            candidate[0], 0, *candidate[2:-1], (0, 0)
        )
    assert main._route_pair_swap(assignments, tasks, {0, 1}, {}, {}, {}) is None


def test_route_pair_swap_rejects_protected_cross_assignment(monkeypatch):
    monkeypatch.setattr(main, "_route_score", lambda *_args: 0.0)
    tasks, assignments = _case()
    protected = {0: 0, 1: 1}
    assert main._route_pair_swap(
        assignments, tasks, {0, 1}, {}, protected, {}
    ) is None


def test_route_pair_swap_rejects_missing_inventory(monkeypatch):
    monkeypatch.setattr(main, "_route_score", lambda *_args: 0.0)
    tasks, assignments = _case()
    tasks = [
        (1, tasks[0][1], tasks[0][2], ("PLACE", "COW")),
        (1, tasks[1][1], tasks[1][2], ("PLACE", "SHEEP")),
    ]
    assignments[0]["carried"] = {"COW": 1}
    assignments[1]["carried"] = {"SHEEP": 1}
    for assignment, animal in zip(assignments, ("COW", "SHEEP")):
        candidate = assignment["candidate"]
        assignment["candidate"] = (
            candidate[0], 1, candidate[2], candidate[3],
            ("PLACE", animal), candidate[5], candidate[6], None, candidate[-1],
        )
    assert main._route_pair_swap(assignments, tasks, {0, 1}, {}, {}, {}) is None


def test_route_pair_swap_rejects_negative_joint_score(monkeypatch):
    tasks, assignments = _case()
    monkeypatch.setattr(
        main,
        "_route_score",
        lambda candidate, _tasks, _taken, unit, _targets: 10.0
        if candidate[0] == unit else 0.0,
    )
    assert main._route_pair_swap(assignments, tasks, {0, 1}, {}, {}, {}) is None


def test_route_pair_swap_rejects_underfoot_cross_assignment(monkeypatch):
    monkeypatch.setattr(main, "_route_score", lambda *_args: 0.0)
    tasks, assignments = _case()
    assignments[0]["position"] = (0, 4)
    assert main._route_pair_swap(assignments, tasks, {0, 1}, {}, {}, {}) is None
