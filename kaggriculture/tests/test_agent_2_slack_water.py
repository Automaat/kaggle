import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match
from variants import _environment


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/round46_1_slack_water"
REPLAY = ROOT / "replays/main_vs_champion_42.json"


def _observation():
    replay = json.loads(REPLAY.read_text())
    return copy.deepcopy(replay["steps"][0][0]["observation"])


def _policy(values=None):
    with _environment(values or {}):
        loaded = load_agent(str(CANDIDATE))
    return loaded.module._policy_agent.policy.baseline


def _plant(crop="WHEAT", planted_day=0, yield_units=0, fertilized_until_day=-1):
    return {
        "kind": "PLANT",
        "crop": crop,
        "planted_day": planted_day,
        "yield_units": yield_units,
        "fertilized_until_day": fertilized_until_day,
        "watered_today": False,
        "consecutive_unwatered": 0,
    }


def test_urgent_water_is_never_removed(monkeypatch):
    monkeypatch.setenv("AGENT2_SLACK_WATER", "1")
    policy = _policy()
    observation = _observation()
    policy._observation = observation

    assert policy._keep_task(policy.module, (0, 0, 0, ("WATER!", None)))


def test_safe_water_uses_stable_cohorts(monkeypatch):
    monkeypatch.setenv("AGENT2_SLACK_WATER", "1")
    monkeypatch.setenv("AGENT2_SAFE_WATER_COHORTS", "2")
    monkeypatch.setenv("AGENT2_SAFE_WATER_BONUS", "0")
    policy = _policy()
    observation = _observation()
    observation["day"] = 1
    observation["farms"][0]["tiles"][0][0] = _plant(planted_day=0)
    policy._observation = observation

    assert not policy._keep_task(policy.module, (2, 0, 0, ("WATER", None)))
    observation["day"] = 2
    assert policy._keep_task(policy.module, (2, 0, 0, ("WATER", None)))


def test_yield_water_overrides_cohort(monkeypatch):
    monkeypatch.setenv("AGENT2_SLACK_WATER", "1")
    policy = _policy()
    observation = _observation()
    observation["day"] = 2
    observation["farms"][0]["tiles"][0][1] = _plant(planted_day=0)
    policy._observation = observation

    assert policy._keep_task(policy.module, (2, 1, 0, ("WATER", None)))


def test_underfoot_water_overrides_cohort(monkeypatch):
    monkeypatch.setenv("AGENT2_SLACK_WATER", "1")
    monkeypatch.setenv("AGENT2_SAFE_WATER_BONUS", "0")
    monkeypatch.setenv("AGENT2_SAFE_WATER_UNDERFOOT", "1")
    policy = _policy()
    observation = _observation()
    observation["day"] = 1
    observation["farms"][0]["tiles"][0][0] = _plant(planted_day=0)
    policy._observation = observation
    policy._unit_positions = {(0, 0)}

    assert policy._keep_task(policy.module, (2, 0, 0, ("WATER", None)))


def test_fertilized_production_water_overrides_cohort(monkeypatch):
    monkeypatch.setenv("AGENT2_SLACK_WATER", "1")
    policy = _policy()
    observation = _observation()
    observation["day"] = 7
    observation["farms"][0]["tiles"][0][1] = _plant(
        crop="TOMATO", planted_day=0, fertilized_until_day=7
    )
    policy._observation = observation

    assert policy._keep_task(policy.module, (2, 1, 0, ("WATER", None)))


def test_fertilized_production_water_stops_at_crop_cap(monkeypatch):
    monkeypatch.setenv("AGENT2_SLACK_WATER", "1")
    policy = _policy()
    observation = _observation()
    observation["day"] = 7
    observation["farms"][0]["tiles"][0][1] = _plant(
        crop="TOMATO", planted_day=0, yield_units=3, fertilized_until_day=7
    )
    policy._observation = observation

    tile = observation["farms"][0]["tiles"][0][1]
    assert not policy._water_bonus_pays(policy.module, tile, 7)


def test_service_pressure_removes_only_optional_work(monkeypatch):
    monkeypatch.setenv("AGENT2_SERVICE_RESERVE", "1")
    policy = _policy()
    observation = _observation()
    observation["hour"] = 23
    policy._observation = observation
    tasks = [
        (1, 0, 0, ("FEED", None)),
        (2, 1, 0, ("CARE", None)),
        (3, 2, 0, ("WATER", None)),
    ]

    assert policy._service_pressure_active(tasks, [(0, 0), (1, 0)])
    policy._service_pressure = True
    assert not policy._keep_task(policy.module, tasks[2])
    assert policy._keep_task(policy.module, (0, 2, 0, ("WATER!", None)))
    assert policy._keep_task(policy.module, tasks[0])


def test_adaptive_herd_uses_saved_water_capacity():
    values = {
        "AGENT2_ADAPTIVE_HERD_CAP": "1",
        "AGENT2_SLACK_WATER": "1",
        "AGENT2_DYNAMIC_HERD_MAX": "14",
        "AGENT2_ANIMAL_MARGIN": "-1000000",
    }
    policy = _policy(values)
    with _environment(values):
        policy._set_dynamic_herd(_observation())

    assert len(policy._dynamic_herd) == 14


def test_adaptive_herd_rejects_zero_extra_work_cost():
    values = {
        "AGENT2_ADAPTIVE_HERD_CAP": "1",
        "AGENT2_SLACK_WATER": "1",
        "AGENT2_DYNAMIC_HERD_MAX": "14",
        "AGENT2_DYNAMIC_HERD_MIN": "14",
        "AGENT2_ANIMAL_MARGIN": "-1000000",
        "AGENT2_EXTRA_ANIMAL_WORK": "0",
    }
    policy = _policy(values)
    with _environment(values):
        policy._set_dynamic_herd(_observation())

    assert len(policy._dynamic_herd) == 12


def test_early_second_quadrant_uses_bounded_seed_reserve():
    values = {
        "AGENT2_EARLY_SECOND_QUADRANT": "1",
        "AGENT2_EARLY_LAND_FEED_DAYS": "0",
    }
    policy = _policy(values)
    observation = _observation()
    observation["day"] = 8
    farm = observation["farms"][observation["player"]]
    farm["money"] = 3000
    policy._observation = observation

    with _environment(values):
        assert policy.module._land_orders(farm, 8, 25) == [["BUY_LAND"]]
        assert policy.module._land_orders(farm, 6, 25) == []


def test_early_second_quadrant_keeps_payback_deadline():
    values = {
        "AGENT2_EARLY_SECOND_QUADRANT": "1",
        "AGENT2_EARLY_LAND_START_DAY": "29",
        "AGENT2_EARLY_LAND_LAST_DAY": "29",
        "AGENT2_EARLY_LAND_FEED_DAYS": "0",
    }
    policy = _policy(values)
    observation = _observation()
    observation["day"] = 29
    farm = observation["farms"][observation["player"]]
    farm["money"] = 100000
    policy._observation = observation

    with _environment(values):
        assert policy.module._land_orders(farm, 29, 25) == []


def test_land_bridge_replaces_initial_melons_with_wheat():
    values = {"AGENT2_LAND_BRIDGE_WHEAT": "6"}
    policy = _policy(values)
    observation = _observation()
    farm = observation["farms"][observation["player"]]
    policy._observation = observation
    tiles = list(policy.module._my_tiles(farm))

    with _environment(values):
        plan = policy.module._dynamic_plan(
            tiles,
            0,
            observation["market"]["inventory"],
            observation["town"]["unlocked_shops"],
            len(farm["tiles"]),
            farm["money"],
            observation["private"]["seeds"],
        )

    assert sum(crop == "WHEAT" for crop in plan.values()) == 6


def test_peak_hand_only_runs_inside_selected_window():
    values = {
        "AGENT2_PEAK_HANDS": "13",
        "AGENT2_PEAK_HAND_MIN_ASSETS": "0",
        "AGENT2_PEAK_HAND_START_DAY": "18",
        "AGENT2_PEAK_HAND_END_DAY": "26",
    }
    policy = _policy(values)
    observation = _observation()

    with _environment(values):
        observation["day"] = 17
        policy._set_peak_hands(observation)
        assert policy.module.MAX_HANDS == 12
        observation["day"] = 18
        policy._set_peak_hands(observation)
        assert policy.module.MAX_HANDS == 13
        assert policy._peak_hire_active
        observation["day"] = 27
        policy.module.MAX_HANDS = 12
        policy._set_peak_hands(observation)
        assert policy.module.MAX_HANDS == 12


def test_candidate_finishes_live_episode(monkeypatch):
    monkeypatch.setenv("AGENT2_SLACK_WATER", "1")
    monkeypatch.setenv("AGENT2_CARE_BEFORE_WATER", "1")
    monkeypatch.setenv("AGENT2_PRECARE_URGENCY", "0")
    monkeypatch.setenv("AGENT2_SERVICE_RESERVE", "1")

    _, _, statuses = run_match(str(CANDIDATE), "champion", seed=4600000)

    assert statuses == ["DONE", "DONE"]
