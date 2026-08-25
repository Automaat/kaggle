import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match
from variants import _environment


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/round50_6_exact_pickup"
REPLAY = ROOT / "replays/main_vs_champion_42.json"


def _policy(values=None):
    with _environment(values or {}):
        loaded = load_agent(str(CANDIDATE))
    return loaded.module._policy_agent.policy.baseline


def _observation():
    replay = json.loads(REPLAY.read_text())
    return copy.deepcopy(replay["steps"][0][0]["observation"])


def _pickup(policy):
    return policy.module._pickup_op(
        [4, 4], {}, {"WHEAT": 3}, 10, {}, 13, 10, 0,
    )


def test_pickup_reservation_does_not_exceed_shed_stock():
    policy = _policy()
    policy._observation = _observation()
    policy._observation["day"] = 18

    loads = [_pickup(policy), _pickup(policy), _pickup(policy)]

    assert sum(load[2] for load in loads if load is not None) == 3
    assert loads[-1] is None


def test_pickup_reservation_is_inactive_for_fifty_tiles():
    policy = _policy({"AGENT2_LAND": "1"})
    policy._observation = _observation()
    policy._observation["day"] = 18

    loads = [_pickup(policy), _pickup(policy)]

    assert loads[0] == loads[1]


def test_capacity_delivery_keeps_reserved_pickup():
    policy = _policy()
    observation = _observation()
    observation["day"] = 18
    observation["hour"] = 17
    farm = observation["farms"][observation["player"]]
    farm["farmer"] = [4, 4]
    farm["hands"] = [[4, 4]]
    observation["private"]["shed"] = {"WHEAT": 3}
    observation["private"]["inventories"] = [{"STRAWBERRY": 100}, {}]
    action = {
        "farmer": ["PICKUP", "WHEAT", 2],
        "hands": [["PICKUP", "WHEAT", 1]],
        "market": [],
    }

    policy._apply_capacity_delivery(observation, action)

    assert action["farmer"] == ["PICKUP", "WHEAT", 2]
    assert action["hands"] == [["PICKUP", "WHEAT", 1]]


def test_capacity_delivery_releases_prior_delivery_unit_for_pickup():
    policy = _policy()
    observation = _observation()
    observation["day"] = 18
    observation["hour"] = 17
    farm = observation["farms"][observation["player"]]
    farm["farmer"] = [4, 3]
    farm["hands"] = [[4, 4]]
    observation["private"]["shed"] = {"WHEAT": 3}
    observation["private"]["inventories"] = [{"STRAWBERRY": 100}, {}]
    first = {"farmer": ["PASS"], "hands": [["PASS"]], "market": []}
    policy._apply_capacity_delivery(observation, first)
    assert 0 in policy._delivery_units

    observation["hour"] = 18
    farm["farmer"] = [4, 4]
    second = {
        "farmer": ["PICKUP", "WHEAT", 2],
        "hands": [["PICKUP", "WHEAT", 1]],
        "market": [],
    }
    policy._apply_capacity_delivery(observation, second)

    assert 0 not in policy._delivery_units
    assert second["farmer"] == ["PICKUP", "WHEAT", 2]
    assert second["hands"] == [["PICKUP", "WHEAT", 1]]


def test_candidate_finishes_live_episode():
    _, _, statuses = run_match(str(CANDIDATE), "champion", seed=5001030)

    assert statuses == ["DONE", "DONE"]
