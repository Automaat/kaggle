import pathlib
import sys
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/round53_2_market_profile"


def _scheduler():
    loaded = load_agent(str(CANDIDATE))
    baseline = loaded.module._policy_agent.policy.baseline
    return baseline._economic_scheduler.__class__()


def _module():
    return SimpleNamespace(
        ANIMALS={"COW": {}, "SHEEP": {}, "GOOSE": {}},
        CROPS={},
        LAST_DAY=29,
        _can_do=lambda operation, item, inventory: True,
    )


def _observation(opponent_money):
    farm = {"tiles": [[None]], "money": 1000}
    opponent = {"tiles": [[None]], "money": opponent_money}
    return {
        "day": 1,
        "hour": 0,
        "player": 0,
        "farms": [farm, opponent],
        "market": {"prices": {}},
    }


def _capture(scheduler, opponent_money):
    scheduler.capture(
        _module(),
        _observation(opponent_money),
        [(0, 0, 0, ("WATER!", None))],
        [(0, 0)],
        [{}],
        {},
    )


def test_low_opponent_cash_selects_urgent_profile():
    scheduler = _scheduler()

    _capture(scheduler, 48)

    assert scheduler.market_profile == "urgent"
    assert scheduler.values[0] == 1100


def test_high_opponent_cash_selects_route_profile():
    scheduler = _scheduler()

    _capture(scheduler, 49)

    assert scheduler.market_profile == "route"
    assert scheduler.values[0] == 1300


def test_profile_selection_is_latched():
    scheduler = _scheduler()
    _capture(scheduler, 48)

    _capture(scheduler, 1000)

    assert scheduler.market_profile == "urgent"


def test_candidate_finishes_live_episode():
    _, _, statuses = run_match(str(CANDIDATE), "champion", seed=5300300)

    assert statuses == ["DONE", "DONE"]
