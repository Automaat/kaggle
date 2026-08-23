import json
from collections import Counter
from dataclasses import dataclass

from .crop_ledger import CROP_SPECS
from .market_ledger import CROPS, buy_quote
from .milp_oracle import (
    ExistingPlant,
    OracleInput,
    input_sha256,
    solve_oracle,
    verify_result,
)


LAST_DAY = 29
SHED_CAPACITY = 100


@dataclass(frozen=True, slots=True)
class DailySolveRecord:
    day: int
    source_step: int
    input_sha256: str
    success: bool
    status: int
    mip_gap: float | None
    wall_seconds: float
    variable_count: int
    constraint_count: int
    forecast_terminal_cash: float | None
    target_counts: tuple[tuple[str, int], ...]
    verification_errors: tuple[str, ...]
    failure_reason: str | None


def _registered_wheat_demand(day):
    if day < 2 or day == LAST_DAY:
        return 0
    if day < 6:
        return 4
    if day < 10:
        return 8
    return 12


def _empty_crop_positions(tiles):
    return tuple(
        (x, y)
        for y, row in enumerate(tiles)
        for x, tile in enumerate(row)
        if tile is None
    )


def _existing_plants(tiles):
    result = []
    for y, row in enumerate(tiles):
        for x, tile in enumerate(row):
            if not isinstance(tile, dict) or tile.get("kind") != "PLANT":
                continue
            result.append(
                ExistingPlant(
                    (x, y),
                    tile["crop"],
                    int(tile["planted_day"]),
                    int(tile["yield_units"]),
                    bool(tile["watered_today"]),
                    int(tile["consecutive_unwatered"]),
                    int(tile["fertilized_until_day"]),
                )
            )
    return tuple(result)


def build_oracle_input(world):
    values = json.loads(world.data)
    day = world.step // 24
    horizon = LAST_DAY - day + 1
    farm = values["farms"][world.player]
    private = values["private"]
    tiles = farm["tiles"]
    shed = private["shed"]
    seeds = private["seeds"]
    inventory = values["market"]["inventory"]
    crop_storage = SHED_CAPACITY - sum(
        quantity for item, quantity in shed.items() if item not in CROPS
    )
    crop_storage = max(0, crop_storage)
    empty_tiles = len(_empty_crop_positions(tiles))
    wheat_price = float(buy_quote("WHEAT", int(inventory["WHEAT"])))
    return OracleInput(
        source_step=int(world.step),
        terminal_step=718,
        cash=float(farm["money"]),
        cash_reserve=min(400.0, float(farm["money"])),
        seeds=tuple(int(seeds[crop]) for crop in CROPS),
        goods=tuple(int(shed[crop]) for crop in CROPS),
        existing_plants=_existing_plants(tiles),
        tile_capacity=(empty_tiles,) * horizon,
        action_capacity=(100,) * horizon,
        crop_storage_capacity=(crop_storage,) * horizon,
        wheat_demand=tuple(
            _registered_wheat_demand(value) for value in range(day, LAST_DAY + 1)
        ),
        fixed_cash_flow=(0.0,) * horizon,
        market_order_slots=(5,) * horizon,
        base_inventory=tuple(
            tuple(int(inventory[crop]) for crop in CROPS) for _ in range(horizon)
        ),
        wheat_buy_price=(wheat_price,) * horizon,
        first_plant_day=day,
        terminal_return_actions=4,
        sale_unit_limit=100,
        scenario="no-future-opponent-orders-v1",
    )


def _target_counts(decisions, day):
    counts = Counter()
    for decision in decisions:
        if decision.plant_day == day:
            counts[decision.crop] += decision.count
    return tuple(sorted(counts.items()))


def _target_map(tiles, counts, released_positions=()):
    size = len(tiles)
    half = size // 2
    crop_positions = sorted(
        {
            *_empty_crop_positions(tiles),
            *released_positions,
        },
        key=lambda position: (
            min(
                abs(position[0] - x) + abs(position[1] - y)
                for x, y in (
                    (half - 1, half - 1),
                    (half, half - 1),
                    (half - 1, half),
                    (half, half),
                )
            ),
            position,
        ),
    )
    all_positions = {
        (x, y)
        for y, row in enumerate(tiles)
        for x, tile in enumerate(row)
        if tile is None
    }
    all_positions.update(released_positions)
    crops = sorted(
        (crop for crop, quantity in counts for _ in range(quantity)),
        key=lambda crop: (
            CROP_SPECS[crop].max_yield_day,
            crop,
        ),
    )
    selected = tuple(
        (position, crops[index] if index < len(crops) else None)
        for index, position in enumerate(crop_positions)
    )
    covered = frozenset(position for position, _crop in selected)
    return selected + tuple(
        (position, None) for position in sorted(all_positions - covered)
    )


def _released_positions(decisions, day):
    return tuple(
        decision.existing_position
        for decision in decisions
        if decision.existing_position is not None
        and decision.harvest_day == day
        and not CROP_SPECS[decision.crop].ongoing
    )


class RollingMilpStrategy:
    def __init__(
        self,
        strategy_type,
        time_limit=120.0,
        mip_rel_gap=0.0,
        solver=solve_oracle,
        verifier=verify_result,
    ):
        self.strategy_type = strategy_type
        self.time_limit = time_limit
        self.mip_rel_gap = mip_rel_gap
        self.solver = solver
        self.verifier = verifier
        self.records = []
        self._day = None
        self._targets = ()
        self._controlled = False

    def reset(self):
        self.records.clear()
        self._day = None
        self._targets = ()
        self._controlled = False

    def prepare(self, world):
        day = world.step // 24
        values = json.loads(world.data)
        tiles = values["farms"][world.player]["tiles"]
        if day != self._day:
            self._solve_day(world, tiles)
        targets = tuple(
            (x, y, crop)
            for (x, y), crop in self._targets
            if tiles[y][x] is None
        )
        return self.strategy_type(targets) if self._controlled else None

    def _solve_day(self, world, tiles):
        day = world.step // 24
        data = None
        try:
            data = build_oracle_input(world)
            result = self.solver(data, self.time_limit, self.mip_rel_gap)
            errors = tuple(self.verifier(data, result))
        except Exception as error:
            self._day = day
            self._targets = ()
            self._controlled = False
            self.records.append(
                DailySolveRecord(
                    day,
                    world.step,
                    "" if data is None else input_sha256(data),
                    False,
                    -1,
                    None,
                    0.0,
                    0,
                    0,
                    None,
                    (),
                    (),
                    f"{type(error).__name__}: {error}",
                )
            )
            return
        counts = _target_counts(result.decisions, day) if result.success else ()
        releases = _released_positions(result.decisions, day) if result.success else ()
        self._day = day
        self._targets = _target_map(tiles, counts, releases) if not errors else ()
        self._controlled = result.success and not errors
        self.records.append(
            DailySolveRecord(
                day,
                world.step,
                result.input_sha256,
                result.success,
                result.status,
                result.mip_gap,
                result.wall_seconds,
                result.variable_count,
                result.constraint_count,
                result.terminal_cash,
                counts,
                errors,
                None if result.success else result.message,
            )
        )
