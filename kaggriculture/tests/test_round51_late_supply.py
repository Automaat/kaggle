import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/round51_1_late_supply"
REPLAY = ROOT / "replays/main_vs_champion_42.json"


def _policy():
    loaded = load_agent(str(CANDIDATE))
    return loaded.module._policy_agent.policy.baseline


def _observation():
    replay = json.loads(REPLAY.read_text())
    return copy.deepcopy(replay["steps"][0][0]["observation"])


def _pickup(policy):
    return policy.module._pickup_op(
        [4, 4], {}, {"FERTILIZER": 3}, 0, {}, 13, 10, 3,
    )


def test_default_reserves_late_fertilizer(monkeypatch):
    monkeypatch.delenv("AGENT2_EXACT_PICKUP_ITEMS", raising=False)
    policy = _policy()
    policy._observation = _observation()
    policy._observation["day"] = 18

    loads = [_pickup(policy) for _ in range(4)]

    assert sum(load[2] for load in loads if load is not None) == 3
    assert loads[-1] is None


def test_capacity_delivery_keeps_fertilizer_pickup(monkeypatch):
    monkeypatch.delenv("AGENT2_EXACT_PICKUP_ITEMS", raising=False)
    policy = _policy()
    observation = _observation()
    observation["day"] = 18
    observation["hour"] = 17
    farm = observation["farms"][observation["player"]]
    farm["farmer"] = [4, 4]
    observation["private"]["shed"] = {"FERTILIZER": 3}
    observation["private"]["inventories"] = [{"STRAWBERRY": 100}]
    action = {
        "farmer": ["PICKUP", "FERTILIZER", 2],
        "hands": [],
        "market": [],
    }

    policy._apply_capacity_delivery(observation, action)

    assert action["farmer"] == ["PICKUP", "FERTILIZER", 2]


def test_candidate_finishes_live_episode():
    _, _, statuses = run_match(str(CANDIDATE), "champion", seed=5001700)

    assert statuses == ["DONE", "DONE"]
