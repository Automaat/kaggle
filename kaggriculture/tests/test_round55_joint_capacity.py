import copy
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/round55_1_joint_capacity"
CONTROL = ROOT / "agents_1.0.x/v1_24_0_market_profile"
REPLAY = ROOT / "replays/main_vs_champion_42.json"


def _observation():
    replay = json.loads(REPLAY.read_text())
    return copy.deepcopy(replay["steps"][0][0]["observation"])


def _policy():
    loaded = load_agent(str(CANDIDATE))
    return loaded.module._policy_agent.policy.baseline


def _plant():
    return {
        "kind": "PLANT",
        "crop": "WHEAT",
        "planted_day": 0,
        "yield_units": 1,
        "fertilized_until_day": -1,
        "watered_today": False,
        "consecutive_unwatered": 0,
    }


def test_control_keeps_safe_water(monkeypatch):
    monkeypatch.setenv("AGENT2_CAPACITY_MODE", "control")
    policy = _policy()
    observation = _observation()
    observation["day"] = 1
    observation["farms"][0]["tiles"][0][0] = _plant()
    policy._observation = observation

    assert policy._keep_task(policy.module, (2, 0, 0, ("WATER", None)))


@pytest.mark.parametrize(
    ("money", "active"),
    [(213.0, True), (214.0, False)],
)
def test_day_three_money_selector(monkeypatch, money, active):
    monkeypatch.delenv("AGENT2_CAPACITY_MODE", raising=False)
    policy = _policy()
    observation = _observation()
    observation["day"] = 3
    observation["farms"][1 - observation["player"]]["money"] = money

    policy._set_capacity_profile(observation)

    assert policy._capacity_profile_active is active


def test_active_capacity_keeps_only_required_water(monkeypatch):
    monkeypatch.delenv("AGENT2_CAPACITY_MODE", raising=False)
    policy = _policy()
    observation = _observation()
    observation["day"] = 1
    observation["farms"][0]["tiles"][0][0] = _plant()
    policy._observation = observation
    policy._capacity_profile_active = True

    assert not policy._keep_task(policy.module, (2, 0, 0, ("WATER", None)))
    assert policy._keep_task(policy.module, (0, 0, 0, ("WATER!", None)))
    observation["day"] = 2
    assert policy._keep_task(policy.module, (2, 0, 0, ("WATER", None)))


def test_capacity_mode_keeps_fifty_tile_strategy(monkeypatch):
    monkeypatch.setenv("AGENT2_LAND", "1")
    policy = _policy()
    observation = _observation()
    observation["day"] = 3
    observation["farms"][1 - observation["player"]]["money"] = 0
    policy._observation = observation

    policy._set_capacity_profile(observation)

    assert policy._capacity_profile_active is True
    assert not policy._capacity_water_active()
    assert policy._capacity_extra_plants(12) == 12


def test_active_capacity_adds_sixteen_plant_slots(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING_FORCE", "1")
    policy = _policy()
    observation = _observation()
    observation["day"] = 12
    farm = observation["farms"][observation["player"]]
    farm["money"] = 10000
    farm["unlocked_quadrants"] = ["NW", "NE", "SW"]
    plants = 0
    for row in farm["tiles"]:
        for index, tile in enumerate(row):
            if plants < 39 and not (
                isinstance(tile, dict) and tile.get("kind") == "PLANT"
            ):
                row[index] = _plant()
                plants += 1
    policy._capacity_profile_active = True

    policy._set_compounding_settings(observation)

    assert policy._compound_day == 12
    assert policy._plant_cap(12) == 58


def test_candidate_finishes_live_episode():
    _, _, statuses = run_match(str(CANDIDATE), str(CONTROL), seed=5500000)

    assert statuses == ["DONE", "DONE"]
