import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_2.0.x/round43_1_compounding_bundle"
CONTROL = ROOT / "agents_1.0.x/v1_17_0_age_aware_herd"
REPLAY = ROOT / "replays/main_vs_champion_42.json"


def _observation():
    replay = json.loads(REPLAY.read_text())
    observation = copy.deepcopy(replay["steps"][0][0]["observation"])
    observation["day"] = 12
    farm = observation["farms"][observation["player"]]
    farm["money"] = 10000
    farm["unlocked_quadrants"] = ["NW", "NE", "SW"]
    plants = 0
    for row in farm["tiles"]:
        for index, tile in enumerate(row):
            if plants < 39 and not (
                    isinstance(tile, dict) and tile.get("kind") == "PLANT"):
                row[index] = {"kind": "PLANT", "crop": "STRAWBERRY"}
                plants += 1
    return observation


def _policy():
    loaded = load_agent(str(CANDIDATE))
    return loaded.module._policy_agent.policy.baseline


def test_forced_bundle_adds_twelve_plant_slots(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING", "1")
    monkeypatch.setenv("AGENT2_COMPOUNDING_FORCE", "1")
    policy = _policy()

    policy._set_compounding_settings(_observation())

    assert policy._compound_day == 12
    assert policy.module.MAX_HANDS == 12
    assert policy._plant_cap(12) == 54


def test_bundle_keeps_cash_for_seed(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING", "1")
    monkeypatch.setenv("AGENT2_COMPOUNDING_FORCE", "1")
    policy = _policy()
    observation = _observation()
    observation["farms"][observation["player"]]["money"] = 519

    policy._set_compounding_settings(observation)

    assert policy._compound_day is None
    assert policy.module.MAX_HANDS == 12


def test_wheat_bundle_uses_wheat_seed_reserve(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING", "1")
    monkeypatch.setenv("AGENT2_COMPOUNDING_FORCE", "1")
    policy = _policy()
    observation = _observation()
    observation["farms"][observation["player"]]["money"] = 520

    policy._set_compounding_settings(observation)

    assert policy._compound_day == 12


def test_compounding_margin_includes_seed_cost():
    policy = _policy()
    observation = _observation()
    module = policy.module
    module._sale_revenue = lambda _crop, _inventory, _units: 48

    margin = policy._compounding_margin(module, observation, "WHEAT", 12, 0, 18, 18)

    assert margin == -72


def test_compound_wheat_can_be_fertilized_once(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING_FERTILIZE", "1")
    policy = _policy()
    policy._compound_day = 12
    tile = {"crop": "WHEAT", "planted_day": 12, "fertilized_until_day": -1}

    assert policy.module._fertilize_pays(tile, "WHEAT", 1, 13)
    assert not policy.module._fertilize_pays(tile, "WHEAT", 2, 14)


def test_every_wheat_cohort_can_be_fertilized_once(monkeypatch):
    monkeypatch.setenv("AGENT2_WHEAT_FERTILIZE", "1")
    policy = _policy()
    tile = {"crop": "WHEAT", "planted_day": 20, "fertilized_until_day": -1}

    assert policy.module._fertilize_pays(tile, "WHEAT", 1, 21)
    assert not policy.module._fertilize_pays(tile, "WHEAT", 2, 22)


def test_wheat_fertilizer_does_not_create_purchase(monkeypatch):
    monkeypatch.setenv("AGENT2_WHEAT_FERTILIZE", "1")
    policy = _policy()
    observation = _observation()
    observation["day"] = 21
    for row in observation["farms"][observation["player"]]["tiles"]:
        for index, tile in enumerate(row):
            if isinstance(tile, dict) and tile.get("kind") == "PLANT":
                row[index] = {"kind": "PLANT", "crop": "WHEAT", "planted_day": 20}
    policy._observation = observation

    orders = policy.module._fertilizer_orders(
        12, 0, {}, observation["market"]["prices"], 1000
    )

    assert orders == []


def test_active_bundle_stays_active_after_cash_falls(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING", "1")
    monkeypatch.setenv("AGENT2_COMPOUNDING_FORCE", "1")
    policy = _policy()
    observation = _observation()
    policy._set_compounding_settings(observation)
    observation["day"] = 13
    observation["farms"][observation["player"]]["money"] = 0
    policy.module.MAX_HANDS = 12

    policy._set_compounding_settings(observation)

    assert policy.module.MAX_HANDS == 12
    assert policy._plant_cap(13) == 54


def test_bundle_returns_to_normal_capacity_on_release_day(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING", "1")
    monkeypatch.setenv("AGENT2_COMPOUNDING_FORCE", "1")
    policy = _policy()
    observation = _observation()
    policy._set_compounding_settings(observation)
    observation["day"] = 18
    policy.module.MAX_HANDS = 12

    policy._set_compounding_settings(observation)

    assert policy.module.MAX_HANDS == 12
    assert policy._plant_cap(18) == 48


def test_active_bundle_keeps_hires_inside_market_limit(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING_HANDS", "13")
    policy = _policy()
    policy._compound_day = 12
    policy._observation = _observation()
    action = {
        "market": [
            ["SELL", "MILK", 3],
            *[["BUY_SEED", "STRAWBERRY", 1] for _index in range(9)],
            ["HIRE"],
            ["HIRE"],
        ]
    }

    policy._prioritize_hires(action)

    assert action["market"][:3] == [
        ["SELL", "MILK", 3],
        ["HIRE"],
        ["HIRE"],
    ]
    assert len(action["market"]) == 10


def test_compounding_candidate_finishes_live_episode(monkeypatch):
    monkeypatch.setenv("AGENT2_COMPOUNDING", "1")
    monkeypatch.setenv("AGENT2_COMPOUNDING_FORCE", "1")
    _, _, statuses = run_match(str(CANDIDATE), str(CONTROL), seed=73)

    assert statuses == ["DONE", "DONE"]
