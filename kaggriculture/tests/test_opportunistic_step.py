import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import main


def _candidate(priority, x, y):
    return (0, priority, x, y, ("WATER", None), 1, 1, None, (1, 0))


def test_opportunistic_step_uses_equal_length_work_tile(monkeypatch):
    monkeypatch.setattr(main, "ROUTE_OPPORTUNISTIC_MODE", "any")
    candidates = [_candidate(2, 0, 1)]
    selected = main._opportunistic_step((0, 0), (2, 2), ["EAST"], candidates, 2)
    assert selected == ["SOUTH"]
    assert main._step_toward(main._moved_position((0, 0), selected), (2, 2)) is not None


def test_opportunistic_step_priority_mode_rejects_worse_work(monkeypatch):
    monkeypatch.setattr(main, "ROUTE_OPPORTUNISTIC_MODE", "priority")
    candidates = [_candidate(5, 0, 1)]
    selected = main._opportunistic_step((0, 0), (2, 2), ["EAST"], candidates, 2)
    assert selected == ["EAST"]


def test_opportunistic_step_priority_mode_accepts_equal_work(monkeypatch):
    monkeypatch.setattr(main, "ROUTE_OPPORTUNISTIC_MODE", "priority")
    candidates = [_candidate(2, 0, 1)]
    selected = main._opportunistic_step((0, 0), (2, 2), ["EAST"], candidates, 2)
    assert selected == ["SOUTH"]


def test_opportunistic_step_keeps_path_when_frozen_tile_has_work(monkeypatch):
    monkeypatch.setattr(main, "ROUTE_OPPORTUNISTIC_MODE", "any")
    candidates = [_candidate(2, 1, 0), _candidate(2, 0, 1)]
    selected = main._opportunistic_step((0, 0), (2, 2), ["EAST"], candidates, 2)
    assert selected == ["EAST"]


def test_opportunistic_step_keeps_emergency_path(monkeypatch):
    monkeypatch.setattr(main, "ROUTE_OPPORTUNISTIC_MODE", "any")
    candidates = [_candidate(0, 0, 1)]
    selected = main._opportunistic_step((0, 0), (2, 2), ["EAST"], candidates, 0)
    assert selected == ["EAST"]


def test_opportunistic_step_requires_two_shortest_axes(monkeypatch):
    monkeypatch.setattr(main, "ROUTE_OPPORTUNISTIC_MODE", "any")
    candidates = [_candidate(2, 0, 1)]
    selected = main._opportunistic_step((0, 0), (2, 0), ["EAST"], candidates, 2)
    assert selected == ["EAST"]
