import importlib
import json
import pathlib
import sys
from dataclasses import dataclass


TOOLS = pathlib.Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

market = importlib.import_module("economics.market_ledger")
oracle = importlib.import_module("economics.milp_oracle")
rolling = importlib.import_module("economics.rolling_milp")
CROPS = market.CROPS
CropDecision = oracle.CropDecision
OracleResult = oracle.OracleResult
input_sha256 = oracle.input_sha256
RollingMilpStrategy = rolling.RollingMilpStrategy
build_oracle_input = rolling.build_oracle_input


@dataclass(frozen=True)
class World:
    step: int
    player: int
    data: str


@dataclass(frozen=True)
class Strategy:
    targets: tuple


def _world(step=0, filled=(), plant=None):
    tiles = [
        [None if x < 5 and y < 5 else "LOCKED" for x in range(10)]
        for y in range(10)
    ]
    for x, y in filled:
        tiles[y][x] = {"kind": "STRUCTURE"}
    if plant is not None:
        x, y = plant
        tiles[y][x] = {
            "kind": "PLANT",
            "crop": "CARROT",
            "planted_day": 0,
            "yield_units": 2,
            "watered_today": True,
            "consecutive_unwatered": 0,
            "fertilized_until_day": -1,
        }
    shed = {crop: 0 for crop in CROPS}
    shed.update({"EGG": 0, "MILK": 0, "WOOL": 0, "FERTILIZER": 0})
    shed.update({"GOOSE": 0, "COW": 2, "SHEEP": 0})
    values = {
        "farms": [{"money": 3000.0, "tiles": tiles}],
        "private": {
            "shed": shed,
            "seeds": {crop: 0 for crop in CROPS},
            "inventories": [{}],
        },
        "market": {"inventory": {crop: 10_000 for crop in CROPS}},
    }
    return World(step, 0, json.dumps(values))


def _result(data, decisions=(), success=True):
    return OracleResult(
        success,
        0 if success else 2,
        "ok" if success else "failed",
        0.0 if success else None,
        0.25,
        10,
        5,
        9000.0 if success else None,
        6000.0 if success else None,
        tuple(decisions) if success else (),
        (),
        (),
        (),
        (0,) * len(CROPS) if success else None,
        data.scenario,
        input_sha256(data),
    )


def test_live_adapter_builds_exact_current_crop_state():
    data = build_oracle_input(_world(plant=(0, 0)))
    assert data.current_day == 0
    assert data.cash == 3000
    assert data.cash_reserve == 400
    assert data.tile_capacity == (24,) * 30
    assert data.crop_storage_capacity == (98,) * 30
    assert len(data.existing_plants) == 1
    assert data.existing_plants[0].position == (0, 0)
    assert data.existing_plants[0].yield_units == 2
    assert data.wheat_demand[:11] == (0, 0, 4, 4, 4, 4, 8, 8, 8, 8, 12)


def test_strategy_solves_once_per_day_and_keeps_targets_stable():
    calls = []

    def solver(data, time_limit, gap):
        calls.append((data.current_day, time_limit, gap))
        day = data.current_day
        decisions = (
            CropDecision("CARROT", day, day + 2, day + 2, 9, 1, None),
            CropDecision("MELON", day, day + 10, day + 10, 4, 1, None),
        )
        return _result(data, decisions)

    planner = RollingMilpStrategy(
        Strategy,
        time_limit=20,
        mip_rel_gap=0.01,
        solver=solver,
        verifier=lambda data, result: (),
    )
    first = planner.prepare(_world())
    assert len(first.targets) == 25
    assert sum(crop == "CARROT" for _x, _y, crop in first.targets) == 9
    assert sum(crop == "MELON" for _x, _y, crop in first.targets) == 4
    occupied = tuple((x, y) for x, y, _crop in first.targets[:2])
    second = planner.prepare(_world(step=1, filled=occupied))
    assert len(second.targets) == 23
    assert calls == [(0, 20, 0.01)]
    planner.prepare(_world(step=24, filled=occupied))
    assert calls == [(0, 20, 0.01), (1, 20, 0.01)]
    assert [record.day for record in planner.records] == [0, 1]


def test_failed_daily_solve_returns_frozen_strategy():
    planner = RollingMilpStrategy(
        Strategy,
        solver=lambda data, time_limit, gap: _result(data, success=False),
        verifier=lambda data, result: (),
    )
    assert planner.prepare(_world()) is None
    assert len(planner.records) == 1
    assert not planner.records[0].success


def test_successful_empty_plan_blocks_frozen_crop_targets():
    planner = RollingMilpStrategy(
        Strategy,
        solver=lambda data, time_limit, gap: _result(data),
        verifier=lambda data, result: (),
    )
    strategy = planner.prepare(_world())
    assert len(strategy.targets) == 25
    assert all(crop is None for _x, _y, crop in strategy.targets)


def test_released_existing_crop_tile_gets_deferred_policy_target():
    calls = []

    def solver(data, time_limit, gap):
        calls.append(data.current_day)
        decisions = (
            CropDecision("CARROT", None, 0, 0, 1, 2, (0, 0)),
            CropDecision("CARROT", 0, 2, 2, 13, 1, None),
        )
        return _result(data, decisions)

    planner = RollingMilpStrategy(
        Strategy,
        solver=solver,
        verifier=lambda data, result: (),
    )
    before_harvest = planner.prepare(_world(plant=(0, 0)))
    assert len(before_harvest.targets) == 24
    after_harvest = planner.prepare(_world(step=1))
    assert len(after_harvest.targets) == 25
    assert any((x, y) == (0, 0) for x, y, _crop in after_harvest.targets)
    assert calls == [0]


def test_solver_exception_falls_back_once_for_the_day():
    calls = []

    def solver(data, time_limit, gap):
        calls.append(data.current_day)
        raise RuntimeError("solver failed")

    planner = RollingMilpStrategy(
        Strategy,
        solver=solver,
        verifier=lambda data, result: (),
    )
    assert planner.prepare(_world()) is None
    assert planner.prepare(_world(step=1)) is None
    assert calls == [0]
    assert planner.records[0].failure_reason == "RuntimeError: solver failed"
