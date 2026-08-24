import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match
from variants import _environment


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/round47_1_market_compounding"
REPLAY = ROOT / "replays/main_vs_champion_42.json"


def _observation():
    replay = json.loads(REPLAY.read_text())
    return copy.deepcopy(replay["steps"][0][0]["observation"])


def _policy(values=None):
    with _environment(values or {}):
        loaded = load_agent(str(CANDIDATE))
    return loaded.module._policy_agent.policy.baseline


def _plan(policy, observation):
    farm = observation["farms"][observation["player"]]
    policy._observation = observation
    return policy.module._dynamic_plan(
        list(policy.module._my_tiles(farm)),
        0,
        observation["market"]["inventory"],
        observation["town"]["unlocked_shops"],
        len(farm["tiles"]),
        farm["money"],
        observation["private"]["seeds"],
    )


def test_default_opening_has_six_wheat_tiles():
    policy = _policy()

    plan = _plan(policy, _observation())

    assert sum(crop == "WHEAT" for crop in plan.values()) == 6


def test_default_melon_cap_is_thirteen():
    policy = _policy()

    assert policy.module.MELON_TILE_CAP == 13


def test_legacy_melon_cap_override_still_works():
    policy = _policy({"KAGG_MELON_TILE_CAP": "9"})

    assert policy.module.MELON_TILE_CAP == 9


def test_opening_bridge_can_be_disabled():
    values = {"AGENT2_LAND_BRIDGE_WHEAT": "0"}
    policy = _policy(values)

    with _environment(values):
        plan = _plan(policy, _observation())

    assert all(crop != "WHEAT" for crop in plan.values())


def test_candidate_finishes_live_episode():
    _, _, statuses = run_match(str(CANDIDATE), "champion", seed=4701000)

    assert statuses == ["DONE", "DONE"]
