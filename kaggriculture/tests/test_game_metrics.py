import copy
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from game_metrics import MetricsCollector, aggregate_reports
from scorecard import _effective_status, _measured_agent


def _plant(crop="WHEAT", yield_units=0, watered=False):
    return {
        "kind": "PLANT",
        "crop": crop,
        "planted_day": 0,
        "yield_units": yield_units,
        "watered_today": watered,
        "consecutive_unwatered": 1,
        "fertilized_until_day": -1,
    }


def _animal(fed=False, cared=False, yield_units=0):
    return {
        "kind": "PASTURE",
        "animal": "COW",
        "placed_day": 0,
        "yield_units": yield_units,
        "fed_today": fed,
        "cared_today": cared,
        "consecutive_unfed": 1,
        "fertilizer_available": True,
    }


def _observation(plant=None, animal=None, day=0, hour=0, step=0):
    farm = {
        "money": 1000,
        "tiles": [[plant, animal], [None, "LOCKED"]],
        "farmer": [0, 0],
        "hands": [[1, 0]],
        "unlocked_quadrants": ["NW"],
    }
    return {
        "player": 0,
        "day": day,
        "hour": hour,
        "step": step,
        "farms": [farm, copy.deepcopy(farm)],
        "private": {"shed": {}, "inventories": [{}, {}]},
        "market": {
            "prices": {
                "WHEAT": 25,
                "STRAWBERRY": 120,
                "FERTILIZER": 100,
            },
            "inventory": {},
        },
        "town": {"unlocked_shops": []},
    }


def _action(farmer="PASS", hand="PASS", market=None):
    return {
        "farmer": [farmer],
        "hands": [[hand]],
        "market": market or [],
    }


def test_collector_reports_field_and_labour_rates():
    collector = MetricsCollector()
    observation = _observation(_plant(), _animal())
    collector.record(observation, _action("NORTH", "PASS"))

    report = collector.finish(observation, 100, 90)

    assert report["outcome"]["score_delta"] == 10
    assert report["field"]["owned_tile_days"] == 3
    assert report["field"]["productive_tile_days"] == 2
    assert report["field"]["productive_occupancy"] == 2 / 3
    assert report["labour"]["movement_rate"] == 0.5
    assert report["labour"]["idle_rate"] == 0.5
    assert report["daily"][0]["crops"] == {"WHEAT": 1}
    assert report["daily"][0]["animals"] == {"COW": 1}


def test_end_of_day_counts_operations_that_meet_deadlines():
    collector = MetricsCollector()
    observation = _observation(_plant(), _animal(), hour=23, step=23)
    observation["private"]["inventories"][1]["WHEAT"] = 1
    collector.record(observation, _action("WATER", "FEED"))

    report = collector.finish(observation, 1, 1)

    assert report["crops"]["missed_water_rate"] == 0
    assert report["animals"]["missed_feed_rate"] == 0
    assert report["animals"]["missed_care_rate"] == 1


def test_end_of_day_rejects_feed_without_carried_wheat():
    collector = MetricsCollector()
    observation = _observation(None, _animal(), hour=23, step=23)
    collector.record(observation, _action("PASS", "FEED"))

    report = collector.finish(observation, 1, 1)

    assert report["animals"]["missed_feed_rate"] == 1


def test_collector_reports_pickup_calls_and_units():
    collector = MetricsCollector()
    observation = _observation()
    observation["private"]["shed"]["WHEAT"] = 8
    collector.record(observation, {
        "farmer": ["PICKUP", "WHEAT", 3],
        "hands": [["PICKUP", "WHEAT", 7]],
        "market": [],
    })

    report = collector.finish(observation, 1, 1)
    products = report["market"]["by_product"]

    assert products["pickup_requested_calls:WHEAT"] == 2
    assert products["pickup_success_calls:WHEAT"] == 2
    assert products["pickup_units:WHEAT"] == 8


def test_transition_counts_dead_plant_and_lost_value():
    collector = MetricsCollector()
    before = _observation(_plant(yield_units=3), None)
    after = _observation({"kind": "WEED"}, None, day=1, step=24)
    collector.record(before, _action())
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["crop_to_weed"] == 1
    assert report["crops"]["drought_deaths"] == 1
    assert report["crops"]["decayed_to_weed"] == 0
    assert report["crops"]["lost_held_yield_units"] == 3
    assert report["crops"]["drought_expected_yield_units"] == 4
    assert report["capital"]["lost_seed_cost"] == 10
    assert report["crops"]["by_crop"]["drought:WHEAT"] == 1


def test_transition_separates_decay_from_drought():
    collector = MetricsCollector()
    plant = _plant(yield_units=1, watered=True)
    plant["max_lifespan_step"] = 0
    before = _observation(plant, None)
    after = _observation({"kind": "WEED"}, None, step=1)
    collector.record(before, _action())
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["crop_to_weed"] == 1
    assert report["crops"]["drought_deaths"] == 0
    assert report["crops"]["decayed_to_weed"] == 1
    assert report["crops"]["decayed_with_yield"] == 1
    assert report["crops"]["exhausted_to_weed"] == 0
    assert report["crops"]["drought_expected_yield_units"] == 0
    assert report["capital"]["lost_seed_cost"] == 0


def test_transition_counts_harvest_and_escape():
    collector = MetricsCollector()
    before = _observation(_plant(yield_units=4), _animal(yield_units=2), day=2, step=48)
    after = _observation(None, {"kind": "PASTURE"}, day=2, step=49)
    collector.record(before, _action("HARVEST", "PASS"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["harvested_units"] == 4
    assert report["animals"]["escaped"] == 1
    assert report["animals"]["escaped_held_yield_units"] == 2
    assert report["animals"]["escaped_with_yield"] == 1
    assert report["animals"]["premature_escapes"] == 1
    assert report["animals"]["escaped_future_productions"] > 0


def test_transition_counts_lost_care_bonus_and_move_success():
    collector = MetricsCollector()
    animal = _animal()
    animal["pending_care_bonus"] = 2
    before = _observation(None, animal, hour=23, step=23)
    after = _observation(None, _animal(), day=1, step=24)
    collector.record(before, _action("EAST", "PASS"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["animals"]["lost_pending_care_units"] == 2
    assert report["daily"][0]["lost_pending_care_units"] == 2
    assert report["labour"]["successful_move_rate"] == 0


def test_illegal_feed_does_not_preserve_pending_care():
    collector = MetricsCollector()
    animal = _animal()
    animal["pending_care_bonus"] = 2
    before = _observation(None, animal, hour=23, step=23)
    after = _observation(None, _animal(), day=1, step=24)
    collector.record(before, _action("PASS", "FEED"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["animals"]["lost_pending_care_units"] == 2


def test_transition_counts_lost_care_bonus_on_escape():
    collector = MetricsCollector()
    animal = _animal()
    animal["pending_care_bonus"] = 2
    before = _observation(None, animal, hour=23, step=23)
    after = _observation(None, {"kind": "PASTURE"}, day=1, step=24)
    collector.record(before, _action())
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["animals"]["lost_pending_care_units"] == 2
    assert report["daily"][0]["lost_pending_care_units"] == 2


def test_transition_counts_successful_moves():
    collector = MetricsCollector()
    before = _observation(None, None)
    after = _observation(None, None, step=1)
    after["farms"][0]["farmer"] = [1, 0]
    collector.record(before, _action("EAST", "PASS"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["labour"]["successful_move_rate"] == 1
    assert report["labour"]["invalid_moves"] == 0


def test_market_metrics_are_labeled_as_requested_and_quoted():
    collector = MetricsCollector()
    observation = _observation(None, None)
    collector.record(
        observation,
        _action(market=[["SELL", "STRAWBERRY", 10]]),
    )

    report = collector.finish(observation, 1, 1)

    products = report["market"]["by_product"]
    assert products["requested_sold:STRAWBERRY"] == 10
    assert products["quoted_revenue:STRAWBERRY"] == 1200


def test_immature_harvest_is_not_counted():
    collector = MetricsCollector()
    before = _observation(_plant("MELON", yield_units=1), None)
    after = _observation(_plant("MELON", yield_units=1), None, step=1)
    collector.record(before, _action("HARVEST"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["harvested_units"] == 0


def test_harvested_crop_yield_is_not_counted_as_lost_on_death():
    collector = MetricsCollector()
    plant = _plant("TOMATO", yield_units=3)
    before = _observation(plant, None, day=8, hour=23, step=215)
    after = _observation({"kind": "WEED"}, None, day=9, step=216)
    collector.record(before, _action("HARVEST"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["harvested_units"] == 3
    assert report["crops"]["lost_held_yield_units"] == 0


def test_harvested_crop_is_not_counted_as_missed_water():
    collector = MetricsCollector()
    before = _observation(_plant(yield_units=4), None, day=2, hour=23, step=71)
    after = _observation(None, None, day=3, step=72)
    collector.record(before, _action("HARVEST"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["harvested_units"] == 4
    assert report["crops"]["missed_water_rate"] == 0


def test_hour_23_harvest_is_included_in_overflow_exposure():
    collector = MetricsCollector()
    before = _observation(_plant(yield_units=4), None, day=2, hour=23, step=71)
    before["private"]["shed"]["WHEAT"] = 99
    after = _observation(None, None, day=3, step=72)
    after["private"]["shed"]["WHEAT"] = 100
    collector.record(before, _action("HARVEST"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["logistics"]["eod_carried_units"] == 4
    assert report["logistics"]["shed_overflow_exposure"] == 3
    assert report["logistics"]["shed_discarded_units"] == 3
    assert report["market"]["by_product"]["eod_discarded:WHEAT"] == 3
    assert report["daily"][0]["discarded_units"] == 3


def test_hour_23_sale_frees_room_before_inventory_drop():
    collector = MetricsCollector()
    before = _observation(_plant(yield_units=4), None, day=2, hour=23, step=71)
    before["private"]["shed"]["WHEAT"] = 99
    after = _observation(None, None, day=3, step=72)
    after["private"]["shed"]["WHEAT"] = 53
    collector.record(before, _action("HARVEST", market=[["SELL", "WHEAT", 50]]))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["logistics"]["shed_overflow_exposure"] == 3
    assert report["logistics"]["shed_discarded_units"] == 0


def test_hour_23_sale_does_not_restore_explicit_drop_overflow():
    collector = MetricsCollector()
    before = _observation(None, None, day=2, hour=23, step=71)
    before["private"]["shed"]["WHEAT"] = 99
    before["private"]["inventories"][0]["WHEAT"] = 4
    after = _observation(None, None, day=3, step=72)
    after["private"]["shed"]["WHEAT"] = 50
    collector.record(before, _action("DROP", market=[["SELL", "WHEAT", 50]]))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["logistics"]["shed_discarded_units"] == 3
    assert report["market"]["by_product"]["eod_discarded:WHEAT"] == 3


def test_harvested_animal_yield_is_not_counted_as_lost_on_escape():
    collector = MetricsCollector()
    before = _observation(None, _animal(yield_units=2), day=8, hour=23, step=215)
    after = _observation(None, {"kind": "PASTURE"}, day=9, step=216)
    collector.record(before, _action("PASS", "HARVEST"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["animals"]["escaped_held_yield_units"] == 0
    assert report["market"]["by_product"]["animal_harvested:MILK"] == 2


def test_ongoing_production_after_harvest_is_counted():
    collector = MetricsCollector()
    plant = _plant("TOMATO", yield_units=1, watered=True)
    before = _observation(plant, None, day=8, hour=23, step=215)
    after_plant = _plant("TOMATO", yield_units=1)
    after = _observation(after_plant, None, day=9, step=216)
    collector.record(before, _action("HARVEST"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["by_crop"]["yield_generated:TOMATO"] == 1


def test_care_bonus_clipped_by_animal_cap_is_counted():
    collector = MetricsCollector()
    animal = _animal(fed=True, yield_units=5)
    animal["pending_care_bonus"] = 3
    before = _observation(None, animal, day=7, hour=23, step=191)
    after = _observation(None, _animal(yield_units=6), day=8, step=192)
    collector.record(before, _action())
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["animals"]["lost_care_to_cap_units"] == 3
    assert report["animals"]["lost_pending_care_units"] == 3
    assert report["animals"]["lost_base_to_cap_units"] == 0


def test_drought_loss_excludes_completed_crop_production():
    collector = MetricsCollector()
    plant = _plant("TOMATO", yield_units=3)
    before = _observation(plant, None, day=11, hour=23, step=287)
    after = _observation({"kind": "WEED"}, None, day=12, step=288)
    collector.record(before, _action("HARVEST"))
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["drought_expected_yield_units"] == 0


def test_hour_23_planting_death_is_counted():
    collector = MetricsCollector()
    before = _observation(None, None, day=11, hour=23, step=287)
    before["private"]["seeds"] = {"STRAWBERRY": 1}
    after = _observation({"kind": "WEED"}, None, day=12, step=288)
    action = _action()
    action["farmer"] = ["PLANT", "STRAWBERRY"]
    collector.record(before, action)
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["planted_tiles"] == 1
    assert report["crops"]["drought_deaths"] == 1
    assert report["capital"]["lost_seed_cost"] == 100


def test_planting_is_atomically_blocked_when_seed_demand_is_too_high():
    collector = MetricsCollector()
    before = _observation(None, None)
    before["private"]["seeds"] = {"WHEAT": 1}
    after = _observation(None, None, step=1)
    action = _action()
    action["farmer"] = ["PLANT", "WHEAT"]
    action["hands"] = [["PLANT", "WHEAT"]]
    collector.record(before, action)
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["crops"]["planted_tiles"] == 0
    assert report["capital"]["planted_seed_cost"] == 0


def test_unfed_animal_base_production_clipped_by_cap_is_counted():
    collector = MetricsCollector()
    animal = _animal(yield_units=6)
    animal["consecutive_unfed"] = 0
    before = _observation(None, animal, day=7, hour=23, step=191)
    after_animal = _animal(yield_units=6)
    after_animal["consecutive_unfed"] = 1
    after = _observation(None, after_animal, day=8, step=192)
    collector.record(before, _action())
    collector.record(after, _action())

    report = collector.finish(after, 1, 1)

    assert report["animals"]["lost_base_to_cap_units"] == 1


def test_illegal_fertilizer_operations_are_not_counted():
    collector = MetricsCollector()
    observation = _observation(_plant(), _animal())
    observation["farms"][0]["hands"][0] = [1, 0]
    observation["farms"][0]["tiles"][0][1]["fertilizer_available"] = False
    collector.record(observation, _action("FERTILIZE", "COLLECT_FERTILIZER"))

    report = collector.finish(observation, 1, 1)

    assert report["fertilizer"]["used"] == 0
    assert report["fertilizer"]["collected"] == 0


def test_transition_records_money_after_last_action_of_day():
    collector = MetricsCollector()
    before = _observation(None, None, hour=23, step=23)
    after = _observation(None, None, day=1, step=24)
    after["farms"][0]["money"] = 1500
    collector.record(before, _action())
    collector.record(after, _action())

    report = collector.finish(after, 1500, 1)

    assert report["daily"][0]["money_close"] == 1500


def test_wrap_preserves_observation_before_agent_mutation():
    collector = MetricsCollector()

    def mutating_agent(observation):
        observation["farms"][0]["money"] = 0
        return _action()

    observation = _observation(None, None)
    collector.wrap(mutating_agent)(observation)
    report = collector.finish(_observation(None, None), 1, 1)

    assert report["capital"]["mean_cash"] == 1000


def test_aggregate_reports_adds_mean_and_confidence_margin():
    first = {"outcome": {"score": 10}, "daily": [{"day": 0, "money": 1}]}
    second = {"outcome": {"score": 20}, "daily": [{"day": 0, "money": 2}]}

    aggregate = aggregate_reports([first, second])

    assert aggregate["reports"] == 2
    assert aggregate["metrics"]["outcome.score"]["mean"] == 15
    assert aggregate["metrics"]["outcome.score"]["margin95"] > 0
    assert not any(key.startswith("daily") for key in aggregate["metrics"])
    assert aggregate["daily"][0]["metrics"]["money"]["mean"] == 1.5


def test_aggregate_reports_uses_zero_for_sparse_counters():
    reports = [
        {"market": {"by_product": {"sold:WHEAT": 10}}},
        {"market": {"by_product": {}}},
    ]

    aggregate = aggregate_reports(reports)

    assert aggregate["metrics"]["market.by_product.sold:WHEAT"]["mean"] == 5


def test_aggregate_reports_uses_paired_groups_for_margin():
    reports = [
        {"outcome": {"score": 1}},
        {"outcome": {"score": 1}},
        {"outcome": {"score": 3}},
        {"outcome": {"score": 3}},
    ]

    aggregate = aggregate_reports(reports, [10, 10, 11, 11])

    assert aggregate["metrics"]["outcome.score"]["margin95"] == pytest.approx(1.96)


def test_zero_efficiency_denominators_return_zero():
    collector = MetricsCollector()
    observation = _observation(None, None)
    collector.record(observation, _action())

    report = collector.finish(observation, 1000, 1)

    assert report["efficiency"]["score_per_productive_tile_day"] == 0
    assert report["efficiency"]["score_per_work_action"] == 0


def test_builtin_agents_resolve_to_callables():
    assert callable(_measured_agent("pass"))


def test_missing_agent_calls_are_failures():
    assert _effective_status("DONE", 0, 719) == "ERROR"
    assert _effective_status("DONE", 719, 719) == "DONE"
