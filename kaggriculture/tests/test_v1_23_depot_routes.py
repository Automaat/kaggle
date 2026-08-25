import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

from runner import load_agent, run_match
from variants import _environment


ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "agents_1.0.x/v1_23_0_depot_routes"
CONTROL = ROOT / "agents_1.0.x/v1_21_0_market_compounding"


def _policy():
    loaded = load_agent(str(CANDIDATE))
    return loaded.module._policy_agent.policy.baseline


def _inputs(count=75):
    tiles = [(index % 10, index // 10, None) for index in range(count)]
    result = {(x, y): None for x, y, _tile in tiles}
    inventory = {
        "WHEAT": 9000,
        "CARROT": 10000,
        "TOMATO": 10000,
        "STRAWBERRY": 10000,
        "MELON": 10000,
    }
    return tiles, result, inventory


def test_top_calendar_fills_first_quadrant():
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
        tiles, result, inventory = _inputs(25)
        policy._apply_top_calendar(
            policy.module, result, tiles, 0, inventory, [], 10,
        )
    crops = [crop for crop in result.values() if crop]
    assert len(crops) == 20
    assert crops.count("WHEAT") == 10
    assert crops.count("MELON") == 10


def test_top_calendar_reaches_day_targets():
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
        tiles, result, inventory = _inputs()
        policy._apply_top_calendar(
            policy.module, result, tiles, 9, inventory, [], 10,
        )
        day_nine = sum(crop is not None for crop in result.values())
        result = {(x, y): None for x, y, _tile in tiles}
        policy._apply_top_calendar(
            policy.module, result, tiles, 12, inventory, [], 10,
        )
        day_twelve = sum(crop is not None for crop in result.values())
    assert day_nine == 58
    assert day_twelve == 58


def test_top_calendar_uses_new_land_without_delay():
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
        tiles, result, inventory = _inputs(50)
        policy._apply_top_calendar(
            policy.module, result, tiles, 6, inventory, [], 10,
        )
    assert sum(crop is not None for crop in result.values()) == 42


def test_top_calendar_stops_after_sale_deadline():
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
        tiles, result, inventory = _inputs()
        policy._apply_top_calendar(
            policy.module, result, tiles, 28, inventory, [], 10,
        )
    assert all(crop is None for crop in result.values())


def test_top_calendar_uses_larger_dynamic_herd_budget():
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
    assert policy._top_calendar_target(12) == 58
    assert policy._top_herd_target(3) == 5
    assert policy._top_herd_target(9) == 10
    assert policy._top_herd_target(12) == 14
    assert policy._top_herd_target(15) == 16
    assert int((103 - 58) // 3) == 15


def test_top_herd_target_is_configurable():
    with _environment({"AGENT2_TOP_HERD_FINAL": "20"}):
        policy = _policy()
        target = policy._top_herd_target(15)
    assert target == 20


def test_feed_drain_forecast_counts_both_herds():
    animal = {"animal": "COW"}
    farms = [
        {"tiles": [[animal, None], [None, None]]},
        {"tiles": [[animal, animal], [None, None]]},
    ]
    with _environment({"AGENT2_FORECAST_FEED_DRAIN": "0"}):
        control = _policy().module._projected_inventory(
            {"WHEAT": 10_000}, [], 0, 4,
        )
    with _environment({"AGENT2_FORECAST_FEED_DRAIN": "1"}):
        policy = _policy()
        policy._observation = {"farms": farms}
        projected = policy.module._projected_inventory(
            {"WHEAT": 10_000}, [], 0, 4,
        )
    assert control["WHEAT"] - projected["WHEAT"] == 3 * 4


def test_visible_crop_supply_counts_both_farms():
    farms = [
        {"tiles": [[{"kind": "PLANT", "crop": "WHEAT", "planted_day": 0,
                      "yield_units": 1}]]},
        {"tiles": [[{"kind": "PLANT", "crop": "STRAWBERRY", "planted_day": 0,
                      "yield_units": 2}]]},
    ]
    with _environment({"AGENT2_FORECAST_CROP_SUPPLY": "1"}):
        policy = _policy()
        supply = policy._visible_crop_supply(
            policy.module, {"farms": farms}, 8, 8,
        )
    assert supply["WHEAT"] == 4
    assert supply["STRAWBERRY"] == 10


def test_top_calendar_batches_early_seed_orders():
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
        policy._set_top_calendar_settings({"day": 0})
        early = policy.module.SEED_BUY_BATCH
        policy._set_top_calendar_settings({"day": 6})
        expansion = policy.module.SEED_BUY_BATCH
    assert early == 8
    assert expansion == 14


def test_top_calendar_scales_workers_with_land():
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
    assert policy.module.HANDS_PER_TILE == 0.16


def test_top_calendar_uses_batched_opening_orders():
    action = {"market": []}
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
        policy._apply_top_opening_orders({"day": 0, "hour": 0}, action)
    assert len(action["market"]) == 10
    assert action["market"].count(["HIRE"]) == 4
    assert ["BUY_SEED", "MELON", 5] in action["market"]
    assert ["BUY_SEED", "WHEAT", 8] in action["market"]
    assert action["market"].count(["BUY_ANIMAL", "SHEEP", 1]) == 2


def test_top_calendar_uses_sale_proceeds_for_land():
    action = {"market": [["SELL", "WHEAT", 10], ["HIRE"]]}
    observation = {
        "day": 5,
        "player": 0,
        "farms": [{"money": 300, "unlocked_quadrants": ["NW"]}],
        "market": {"prices": {"WHEAT": 100}},
    }
    with _environment({"AGENT2_TOP_CALENDAR": "1"}):
        policy = _policy()
        policy._apply_top_land_order(observation, action)
    assert action["market"][:2] == [["SELL", "WHEAT", 10], ["BUY_LAND"]]


def test_same_turn_drop_sales_new_products():
    action = {
        "farmer": ["DROP"],
        "hands": [["PASS"]],
        "market": [["SELL", "MILK", 2], ["BUY_SEED", "WHEAT", 1]],
    }
    tiles = [[None for _x in range(10)] for _y in range(10)]
    observation = {
        "player": 0,
        "farms": [{"farmer": [4, 4], "hands": [[0, 0]], "tiles": tiles}],
        "private": {
            "inventories": [
                {"MILK": 3, "STRAWBERRY": 4, "WHEAT": 5, "FERTILIZER": 2},
                {},
            ],
        },
    }
    with _environment({"AGENT2_SAME_TURN_DROP_SELL": "1"}):
        policy = _policy()
        policy._add_same_turn_drop_sales(observation, action)
    assert action["market"] == [
        ["SELL", "MILK", 5],
        ["SELL", "STRAWBERRY", 4],
        ["BUY_SEED", "WHEAT", 1],
    ]


def test_capacity_delivery_drops_and_sells_at_port():
    action = {"farmer": ["PASS"], "hands": [], "market": []}
    tiles = [[None for _x in range(10)] for _y in range(10)]
    observation = {
        "player": 0,
        "day": 21,
        "hour": 17,
        "farms": [{"farmer": [4, 4], "hands": [], "tiles": tiles}],
        "private": {
            "shed": {"WHEAT": 80},
            "inventories": [{"STRAWBERRY": 20}],
        },
        "market": {"prices": {"STRAWBERRY": 100}},
    }
    with _environment({
        "AGENT2_CAPACITY_DELIVERY": "1",
        "AGENT2_CAPACITY_DELIVERY_TARGET": "85",
        "AGENT2_SAME_TURN_DROP_SELL": "1",
    }):
        policy = _policy()
        policy._apply_capacity_delivery(observation, action)
        policy._add_same_turn_drop_sales(observation, action)
    assert action["farmer"] == ["DROP"]
    assert action["market"] == [["SELL", "STRAWBERRY", 20]]


def test_top_calendar_finishes_live_episode(monkeypatch):
    monkeypatch.setenv("AGENT2_TOP_CALENDAR", "1")
    _, _, statuses = run_match(str(CANDIDATE), str(CONTROL), seed=71)
    assert statuses == ["DONE", "DONE"]
