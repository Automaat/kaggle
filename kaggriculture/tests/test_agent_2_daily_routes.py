import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/v1_21_0_market_compounding"


def _package_module(loaded, name):
    return next(module for module in loaded.package_modules if module.__name__ == name)


def test_daily_route_keeps_safe_task_class():
    loaded = load_agent(str(CANDIDATE))
    module = _package_module(loaded, "agent_2.daily_routes")
    scheduler = module.DailyRouteScheduler()
    scheduler.positions = ((0, 0),)
    scheduler.routes = {0: ((2, 0),)}
    scheduler.owners = {(2, 0): 0}
    scheduler.cursors = {0: 0}
    candidates = [
        (0, 0, 0, 1, ("WATER!", None), 1, 1, None, (0, 0)),
        (1, 1, 2, 0, ("HARVEST", None), 2, 2, None, (1, 0)),
    ]

    choice = scheduler.choose(candidates, 0, 0)

    assert choice == 0


def test_daily_route_uses_forward_task_within_detour(monkeypatch):
    monkeypatch.setenv("AGENT2_DAILY_ROUTE_DETOUR", "1")
    loaded = load_agent(str(CANDIDATE))
    module = _package_module(loaded, "agent_2.daily_routes")
    scheduler = module.DailyRouteScheduler()
    scheduler.positions = ((0, 0),)
    scheduler.routes = {0: ((2, 0),)}
    scheduler.owners = {(2, 0): 0}
    scheduler.cursors = {0: 0}
    candidates = [
        (0, 2, 0, 1, ("WATER", None), 1, 1, None, (1, 0)),
        (1, 2, 2, 0, ("WATER", None), 2, 2, None, (1, 0)),
    ]

    choice = scheduler.choose(candidates, 0, 0)

    assert choice == 1


def test_metrics_actions_candidate_finishes(monkeypatch):
    _, _, statuses = run_match(str(CANDIDATE), "champion", seed=44)

    assert statuses == ["DONE", "DONE"]


def test_daily_route_candidate_finishes(monkeypatch):
    monkeypatch.setenv("AGENT2_DAILY_ROUTES", "1")
    monkeypatch.setenv("AGENT2_DAILY_ROUTE_DETOUR", "6")
    monkeypatch.setenv("KAGG_PICKUP_ON_DEMAND", "0")
    monkeypatch.setenv("AGENT2_FEEDER_UNITS", "6")

    _, _, statuses = run_match(str(CANDIDATE), "champion", seed=45)

    assert statuses == ["DONE", "DONE"]
