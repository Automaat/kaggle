import math
import os
import types
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .daily_routes import DailyRouteScheduler
from .economic_scheduler import EconomicTaskScheduler
from .tasks import TaskGraph


BASELINE_NAME = "v1_14_0_central_herd.py"


@dataclass(frozen=True, slots=True)
class BaselineDecision:
    action: dict
    task_graph: TaskGraph


def resolve_baseline_path() -> Path:
    current = Path(__file__).resolve()
    for root in current.parents:
        for relative in (("frozen", BASELINE_NAME), ("agents_1.0.x", BASELINE_NAME)):
            candidate = root.joinpath(*relative)
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(BASELINE_NAME)


class BaselinePolicy:
    def __init__(self, path=None):
        self.path = Path(path).resolve() if path is not None else resolve_baseline_path()
        self.module = None
        self._captured_tasks = None
        self._observation = None
        self._bundle_positions = {}
        self._specialists = set()
        self._wheat_carriers = set()
        self._normal_max_hands = 12
        self._normal_feeder_units = 6
        self._expansion_day = None
        self._normal_seed_batch = 1
        self._seed_expansion_day = None
        self._sale_seed_proceeds = 0
        self._dynamic_herd = []
        self._dynamic_herd_day = None
        self._compound_day = None
        self._compound_extra_plants = 0
        self._compound_target_cap = 0
        self._service_pressure = False
        self._unit_positions = set()
        self._peak_hire_active = False
        self._delivery_day = None
        self._delivery_units = set()
        self._capacity_fast_opponent = False
        self._capacity_profile_active = None
        self._pickup_step = None
        self._pickup_available = {}
        self._pickup_waiters = 0
        self._daily_routes = DailyRouteScheduler()
        self._economic_scheduler = EconomicTaskScheduler()
        self.reset()

    def reset(self) -> None:
        source = self.path.read_text()
        module = types.ModuleType(f"_agent_2_baseline_{id(self)}_{id(source)}")
        module.__file__ = str(self.path)
        exec(compile(source, str(self.path), "exec"), module.__dict__)
        module.MAX_QUADRANTS = int(os.environ.get("AGENT2_LAND", "2"))
        module.MAX_HANDS = int(os.environ.get("AGENT2_MAX_HANDS", "12"))
        module.HANDS_PER_TILE = float(os.environ.get("AGENT2_HANDS_PER_TILE", "0.2"))
        if os.environ.get("AGENT2_TOP_CALENDAR", "0") == "1":
            module.HANDS_PER_TILE = float(os.environ.get(
                "AGENT2_TOP_HANDS_PER_TILE", "0.16"
            ))
        module.HIRES_PER_TURN = int(os.environ.get("AGENT2_HIRE_BATCH", "10"))
        module.SEED_BUY_STOP_HOUR = int(os.environ.get(
            "AGENT2_SEED_BUY_STOP_HOUR", str(module.SEED_BUY_STOP_HOUR)
        ))
        default_radius = "1"
        default_bundles = "1"
        module.TRIP_RADIUS = int(os.environ.get("AGENT2_TRIP_RADIUS", default_radius))
        module.ZONE_PENALTY = int(os.environ.get("AGENT2_ZONE_PENALTY", str(module.ZONE_PENALTY)))
        module.FEEDER_UNITS = int(os.environ.get("AGENT2_FEEDER_UNITS", "6"))
        module.MELON_TILE_CAP = int(os.environ.get(
            "AGENT2_MELON_TILE_CAP", os.environ.get("KAGG_MELON_TILE_CAP", "13")
        ))
        module.ALWAYS_SELL = os.environ.get("KAGG_ALWAYS_SELL", "1") == "1"
        module.PICKUP_ON_DEMAND = os.environ.get(
            "KAGG_PICKUP_ON_DEMAND", "0"
        ) == "1"
        module.CARE_BEFORE_WATER = os.environ.get("AGENT2_CARE_BEFORE_WATER", "0") == "1"
        module.HERD_SPEC = os.environ.get("AGENT2_HERD_SPEC", module.HERD_SPEC)
        if "AGENT2_ROUTE_RL" in os.environ:
            module.ROUTE_RL = os.environ["AGENT2_ROUTE_RL"] == "1"
        if (
            os.environ.get("AGENT2_HIRE_FIRST", "0") == "1"
            or os.environ.get("AGENT2_PEAK_HANDS", "0") != "0"
        ):
            module.MAX_ORDERS = 100
        weights = list(module.ROUTE_RL_WEIGHTS)
        weights[2] = float(os.environ.get("AGENT2_DISTANCE_WEIGHT", str(weights[2])))
        weights[3] = float(os.environ.get("AGENT2_CONTINUATION_WEIGHT", str(weights[3])))
        weights[4] = float(os.environ.get("AGENT2_DENSITY_WEIGHT", str(weights[4])))
        module.ROUTE_RL_WEIGHTS = tuple(weights)
        original = module._protected_underfoot_tasks
        original_selector = module._route_rl_choice
        original_plan = module._dynamic_plan
        original_animal_tasks = module._animal_tasks
        original_sell_orders = module._sell_orders
        original_seed_orders = module._seed_orders
        original_land_orders = module._land_orders
        original_fertilize_pays = module._fertilize_pays
        original_fertilizer_orders = module._fertilizer_orders
        original_projected_inventory = module._projected_inventory
        original_pickup_op = module._pickup_op

        def capture(tasks, units, inventories):
            self._unit_positions = {tuple(position) for position in units}
            self._service_pressure = self._service_pressure_active(tasks, units)
            tasks[:] = [task for task in tasks if self._keep_task(module, task)]
            result = original(tasks, units, inventories)
            self._captured_tasks = tuple(tasks)
            if os.environ.get("AGENT2_DAILY_ROUTES", "1") == "1":
                self._daily_routes.capture(
                    TaskGraph.from_legacy(int(self._observation["day"]), tasks),
                    result,
                    units,
                    inventories,
                )
            if self._economic_scheduler_active():
                self._economic_scheduler.capture(
                    module, self._observation, tasks, units, inventories,
                    self._daily_routes.owners,
                )
            self._wheat_carriers = {
                index for index, inventory in enumerate(inventories)
                if inventory.get("WHEAT", 0) > 0
            }
            self._select_specialists(tasks, units, inventories)
            return result

        def select(player, step, candidates, tasks, taken, unit_index, targets):
            def finish(choice):
                if os.environ.get("AGENT2_DAILY_ROUTES", "1") == "1":
                    choice = self._daily_routes.choose(candidates, choice, unit_index)
                if self._economic_scheduler_active():
                    choice = self._economic_scheduler.choose(candidates, choice, unit_index)
                return self._production_feed_choice(module, candidates, choice)

            if (os.environ.get("AGENT2_CRISIS_FEED", "0") == "1"
                    and int(unit_index) in self._wheat_carriers):
                feed = [candidate for candidate in candidates if candidate[4][0] == "FEED!"]
                if feed:
                    return finish(original_selector(
                        player, step, feed, tasks, taken, unit_index, targets
                    ))
            bundle_mode = os.environ.get("AGENT2_TILE_BUNDLES", default_bundles)
            if bundle_mode != "0":
                position = self._bundle_positions.get((int(player), int(unit_index)))
                local = [candidate for candidate in candidates
                         if candidate[5] == 0
                         and (bundle_mode == "always" or position == (candidate[2], candidate[3]))]
                if local:
                    return finish(min(local, key=lambda candidate: (candidate[1], candidate[0]))[0])
            specialist_count = int(os.environ.get("AGENT2_ANIMAL_SPECIALISTS", "0"))
            if specialist_count > 0 and self._specialists:
                animal = [candidate for candidate in candidates if self._is_animal_task(candidate)]
                crops = [candidate for candidate in candidates if not self._is_animal_task(candidate)]
                feed = [candidate for candidate in animal if candidate[4][0] in {"FEED!", "FEED"}]
                if int(unit_index) in self._specialists and feed:
                    return finish(original_selector(
                        player, step, feed, tasks, taken, unit_index, targets
                    ))
                if (os.environ.get("AGENT2_RESERVE_ANIMAL_TASKS", "0") == "1"
                        and int(unit_index) not in self._specialists and crops):
                    return finish(original_selector(
                        player, step, crops, tasks, taken, unit_index, targets
                    ))
            return finish(original_selector(
                player, step, candidates, tasks, taken, unit_index, targets
            ))

        def plan(tiles, day, inventory, shops, board_size=10, budget=None, seeds=None):
            result = original_plan(tiles, day, inventory, shops, board_size, budget, seeds)
            bridge = int(os.environ.get("AGENT2_LAND_BRIDGE_WHEAT", "10"))
            farm = self._observation["farms"][self._observation["player"]]
            if bridge > 0 and day == 0 and len(farm.get("unlocked_quadrants", ["NW"])) == 1:
                standing_bridge = sum(
                    isinstance(tile, dict)
                    and tile.get("kind") == "PLANT"
                    and tile.get("crop") == "WHEAT"
                    for _x, _y, tile in tiles
                )
                wanted = max(0, bridge - standing_bridge)
                positions = [position for position, crop in result.items() if crop in module.CROPS]
                middle = board_size // 2
                ports = ((middle - 1, middle - 1), (middle, middle - 1),
                         (middle - 1, middle), (middle, middle))
                positions.sort(key=lambda position: (
                    min(
                        abs(position[0] - port[0]) + abs(position[1] - port[1])
                        for port in ports
                    ),
                    position,
                ))
                for position in positions[:wanted]:
                    result[position] = "WHEAT"
            plant_cap = self._plant_cap(day)
            standing_plants = sum(
                isinstance(tile, dict) and tile.get("kind") == "PLANT"
                for _x, _y, tile in tiles
            )
            planned_crops = [position for position, crop in result.items() if crop in module.CROPS]
            plant_excess = max(0, standing_plants + len(planned_crops) - plant_cap) if plant_cap > 0 else 0
            if plant_excess:
                middle = board_size // 2
                ports = ((middle - 1, middle - 1), (middle, middle - 1),
                         (middle - 1, middle), (middle, middle))
                planned_crops.sort(
                    key=lambda position: min(
                        abs(position[0] - port[0]) + abs(position[1] - port[1]) for port in ports
                    ),
                    reverse=True,
                )
                for position in planned_crops[:plant_excess]:
                    result[position] = None
            self._apply_top_calendar(
                module, result, tiles, day, inventory, shops, board_size,
            )
            compound_crop = os.environ.get("AGENT2_COMPOUNDING_CROP", "WHEAT")
            last_start_day = int(os.environ.get("AGENT2_COMPOUNDING_LAST_START_DAY", "13"))
            if (self._compound_day is not None and day <= last_start_day
                    and compound_crop in module.CROPS):
                base_cap = self._base_plant_cap(day)
                positions = [position for position, crop in result.items() if crop in module.CROPS]
                extra = max(0, standing_plants + len(positions) - base_cap)
                middle = board_size // 2
                ports = ((middle - 1, middle - 1), (middle, middle - 1),
                         (middle - 1, middle), (middle, middle))
                positions.sort(
                    key=lambda position: min(
                        abs(position[0] - port[0]) + abs(position[1] - port[1])
                        for port in ports
                    ),
                    reverse=True,
                )
                for position in positions[:extra]:
                    result[position] = compound_crop
            final_crop = os.environ.get("AGENT2_FINAL_EXTRA_CROP", "")
            final_day = int(os.environ.get("AGENT2_PLANT_CAP_FINAL_DAY", "99"))
            if final_crop in module.CROPS and day >= final_day:
                base_cap = int(os.environ.get("AGENT2_FINAL_BASE_CAP", "48"))
                positions = [position for position, crop in result.items() if crop in module.CROPS]
                extra = max(0, standing_plants + len(positions) - base_cap)
                middle = board_size // 2
                ports = ((middle - 1, middle - 1), (middle, middle - 1),
                         (middle - 1, middle), (middle, middle))
                positions.sort(
                    key=lambda position: min(
                        abs(position[0] - port[0]) + abs(position[1] - port[1]) for port in ports
                    ),
                    reverse=True,
                )
                for position in positions[:extra]:
                    result[position] = final_crop
            if os.environ.get("AGENT2_SERVICE_FLOW_LAYOUT", "0") == "1":
                middle = board_size // 2
                ports = ((middle - 1, middle - 1), (middle, middle - 1),
                         (middle - 1, middle), (middle, middle))
                positions = [position for position, crop in result.items() if crop in module.CROPS]
                crops = [result[position] for position in positions]
                order = os.environ.get(
                    "AGENT2_SERVICE_FLOW_ORDER",
                    "CARROT,WHEAT,TOMATO,MELON,STRAWBERRY",
                ).split(",")
                rank = {crop: index for index, crop in enumerate(order)}
                positions.sort(key=lambda position: (
                    min(abs(position[0] - port[0]) + abs(position[1] - port[1]) for port in ports),
                    position,
                ))
                crops.sort(key=lambda crop: (rank.get(crop, len(rank)), crop))
                for position, crop in zip(positions, crops):
                    result[position] = crop
            cap = int(os.environ.get("AGENT2_STRAWBERRY_CAP", "0"))
            if cap <= 0:
                return result
            standing = sum(
                isinstance(tile, dict)
                and tile.get("kind") == "PLANT"
                and tile.get("crop") == "STRAWBERRY"
                for _x, _y, tile in tiles
            )
            planned = [position for position, crop in result.items() if crop == "STRAWBERRY"]
            excess = max(0, standing + len(planned) - cap)
            if excess == 0:
                return result
            ready = [crop for crop in module.CROPS
                     if crop != "STRAWBERRY" and day + module.LIFESPAN[crop] <= module.LAST_DAY]
            if not ready:
                return result
            projected = {
                crop: module._projected_inventory(inventory, shops, day, module.LIFESPAN[crop]).get(
                    crop, module.MARKET_I0
                )
                for crop in ready
            }
            for crop in result.values():
                if crop in projected:
                    projected[crop] += module._effective_yield(crop)
            middle = board_size // 2
            ports = ((middle - 1, middle - 1), (middle, middle - 1),
                     (middle - 1, middle), (middle, middle))
            planned.sort(
                key=lambda position: min(
                    abs(position[0] - port[0]) + abs(position[1] - port[1]) for port in ports
                ),
                reverse=True,
            )
            for position in planned[:excess]:
                crop = max(ready, key=lambda item: module._crop_value(item, projected, day))
                result[position] = crop
                projected[crop] += module._effective_yield(crop)
            return result

        def animal_tasks(tile, day):
            result = original_animal_tasks(tile, day)
            care_animals = set(filter(None, os.environ.get("AGENT2_CARE_ANIMALS", "").split(",")))
            if care_animals and tile["animal"] not in care_animals:
                result = [job for job in result if job[0] != "CARE"]
            if os.environ.get("AGENT2_PRECARE", "1") != "1":
                return result
            feed_pays = not module.FEED_DEADLINE or any(
                production >= day + 1 for production in module._animal_production_days(tile)
            )
            urgency = int(os.environ.get("AGENT2_PRECARE_URGENCY", "1"))
            precare_animals = set(filter(
                None, os.environ.get("AGENT2_PRECARE_ANIMALS", "").split(",")
            ))
            if (not tile["cared_today"] and day < module.LAST_DAY and feed_pays
                    and tile.get("consecutive_unfed", 0) >= urgency
                    and (not precare_animals or tile["animal"] in precare_animals)):
                care = ("CARE", None)
                if care not in result:
                    result.append(care)
            return result

        def sell_orders(*args, **kwargs):
            result = original_sell_orders(*args, **kwargs)
            inventory = args[1]
            self._sale_seed_proceeds = sum(
                module._sale_revenue(item, inventory.get(item, module.MARKET_I0), count)
                for operation, item, count in result if operation == "SELL"
            )
            return result

        def seed_orders(wanted, money, hour=0):
            top_calendar = os.environ.get("AGENT2_TOP_CALENDAR", "0") == "1"
            if os.environ.get(
                "AGENT2_SALE_FUNDED_SEEDS", "1" if top_calendar else "0"
            ) == "1":
                share = float(os.environ.get("AGENT2_SALE_SEED_SHARE", "1"))
                money += self._sale_seed_proceeds * share
            return original_seed_orders(wanted, money, hour)

        def land_orders(farm, day, empty_tiles):
            result = original_land_orders(farm, day, empty_tiles)
            if not result and os.environ.get("AGENT2_TOP_CALENDAR", "0") == "1":
                bought = len(farm.get("unlocked_quadrants", ["NW"])) - 1
                if bought == 0 and 4 <= day <= 9 and module.MAX_QUADRANTS >= 1:
                    feed_reserve = self._land_feed_reserve(module)
                    seed_reserve = int(os.environ.get(
                        "AGENT2_TOP_LAND_SEED_RESERVE", "320"
                    ))
                    needed = module.LAND_PRICES[0] + module.MIN_CASH + feed_reserve + seed_reserve
                    if farm["money"] >= needed:
                        return [["BUY_LAND"]]
            if result or os.environ.get("AGENT2_EARLY_SECOND_QUADRANT", "0") != "1":
                return result
            bought = len(farm.get("unlocked_quadrants", ["NW"])) - 1
            start_day = int(os.environ.get("AGENT2_EARLY_LAND_START_DAY", "7"))
            last_day = int(os.environ.get("AGENT2_EARLY_LAND_LAST_DAY", "10"))
            if (
                bought != 0
                or not start_day <= day <= last_day
                or day > module.LAST_DAY - module.MIN_LAND_PAYBACK_DAYS
                or module.MAX_QUADRANTS < 1
            ):
                return result
            tiles = max(0, int(os.environ.get("AGENT2_EARLY_LAND_SEED_TILES", "12")))
            seed_reserve = max(0.0, float(os.environ.get(
                "AGENT2_EARLY_LAND_SEED_RESERVE", str(module.SEED_RESERVE)
            )))
            feed_reserve = self._land_feed_reserve(module)
            needed = module.LAND_PRICES[0] + module.MIN_CASH + tiles * seed_reserve + feed_reserve
            return [["BUY_LAND"]] if farm["money"] >= needed else result

        def fertilize_pays(tile, crop, age, day):
            if original_fertilize_pays(tile, crop, age, day):
                return True
            if (
                os.environ.get("AGENT2_WHEAT_FERTILIZE", "0") == "1"
                and crop == "WHEAT"
                and age == 1
            ):
                return True
            compound_crop = os.environ.get("AGENT2_COMPOUNDING_CROP", "WHEAT")
            last_start_day = int(os.environ.get("AGENT2_COMPOUNDING_LAST_START_DAY", "13"))
            if (
                os.environ.get("AGENT2_COMPOUNDING_FERTILIZE", "0") == "1"
                and self._compound_day is not None
                and crop == compound_crop
                and self._compound_day <= tile.get("planted_day", -1) <= last_start_day
                and age == 1
            ):
                return True
            final_day = int(os.environ.get("AGENT2_PLANT_CAP_FINAL_DAY", "99"))
            crops = set(filter(
                None, os.environ.get("AGENT2_TERMINAL_FERTILIZE", "").split(",")
            ))
            return crop in crops and tile.get("planted_day", -1) >= final_day and age == 1

        def fertilizer_orders(need, stock, shed, prices, money):
            if os.environ.get("AGENT2_WHEAT_FERTILIZE", "0") == "1":
                obs = self._observation
                day = int(obs["day"])
                farm = obs["farms"][obs["player"]]
                normal_need = sum(
                    isinstance(tile, dict)
                    and tile.get("kind") == "PLANT"
                    and original_fertilize_pays(
                        tile, tile["crop"], day - tile["planted_day"], day
                    )
                    for row in farm["tiles"]
                    for tile in row
                )
                need = min(need, max(stock, normal_need))
            return original_fertilizer_orders(need, stock, shed, prices, money)

        def projected_inventory(inventory, shops, day, days):
            result = original_projected_inventory(inventory, shops, day, days)
            if self._observation is None:
                return result
            feed_factor = float(os.environ.get("AGENT2_FORECAST_FEED_DRAIN", "0"))
            if feed_factor > 0:
                herd = sum(
                    isinstance(tile, dict) and tile.get("animal") in module.ANIMALS
                    for farm in self._observation["farms"]
                    for row in farm["tiles"]
                    for tile in row
                )
                result["WHEAT"] = (
                    result.get("WHEAT", module.MARKET_I0) - herd * days * feed_factor
                )
            supply_factor = float(os.environ.get("AGENT2_FORECAST_CROP_SUPPLY", "0"))
            if supply_factor > 0:
                supply_observation = self._observation
                if os.environ.get("AGENT2_FORECAST_OPPONENT_SUPPLY_ONLY", "0") == "1":
                    player = int(self._observation["player"])
                    supply_observation = {
                        "farms": [self._observation["farms"][1 - player]],
                    }
                supply = self._visible_crop_supply(module, supply_observation, day, days)
                for crop, units in supply.items():
                    result[crop] = result.get(crop, module.MARKET_I0) + units * supply_factor
            return result

        def pickup_op(
            pos, carried, shed, hungry, unplaced, n_units, board_size,
            needs_fertilizer, mine=None,
        ):
            minimum = int(os.environ.get(
                "AGENT2_EXACT_PICKUP_MIN_TARGET_QUADRANTS", "3"
            ))
            start_day = int(os.environ.get("AGENT2_EXACT_PICKUP_START_DAY", "18"))
            active = (
                self._observation is not None
                and os.environ.get("AGENT2_EXACT_PICKUP_RESERVATION", "1") == "1"
                and module.MAX_QUADRANTS + 1 >= minimum
                and int(self._observation["day"]) >= start_day
            )
            if not active or self._observation is None:
                return original_pickup_op(
                    pos, carried, shed, hungry, unplaced, n_units, board_size,
                    needs_fertilizer, mine,
                )
            step = int(self._observation.get(
                "step", self._observation["day"] * 24 + self._observation["hour"]
            ))
            if self._pickup_step != step:
                self._pickup_step = step
                self._pickup_available = dict(shed)
                self._pickup_waiters = 0
            reserved_items = set(filter(None, os.environ.get(
                "AGENT2_EXACT_PICKUP_ITEMS", "WHEAT,FERTILIZER"
            ).split(",")))
            available = dict(shed)
            for item in reserved_items:
                available[item] = self._pickup_available.get(item, 0)
            desired = original_pickup_op(
                pos, carried, shed, hungry, unplaced, n_units, board_size,
                needs_fertilizer, mine,
            )
            load = original_pickup_op(
                pos, carried, available, hungry, unplaced,
                n_units, board_size, needs_fertilizer, mine,
            )
            waiters = int(os.environ.get("AGENT2_EXACT_PICKUP_WAITERS", "0"))
            if (
                load is None
                and desired is not None
                and desired[0] == "PICKUP"
                and desired[1] in reserved_items
                and self._pickup_waiters < waiters
            ):
                self._pickup_waiters += 1
                return ["PASS"]
            if (
                load is not None
                and load[0] == "PICKUP"
                and load[1] in reserved_items
            ):
                item = load[1]
                self._pickup_available[item] = max(
                    0, self._pickup_available.get(item, 0) - load[2]
                )
            return load

        module._protected_underfoot_tasks = capture
        module._route_rl_choice = select
        module._dynamic_plan = plan
        module._animal_tasks = animal_tasks
        module._sell_orders = sell_orders
        module._seed_orders = seed_orders
        module._land_orders = land_orders
        module._fertilize_pays = fertilize_pays
        module._fertilizer_orders = fertilizer_orders
        module._projected_inventory = projected_inventory
        module._pickup_op = pickup_op
        self.module = module
        self._captured_tasks = None
        self._observation = None
        self._bundle_positions = {}
        self._specialists = set()
        self._wheat_carriers = set()
        self._normal_max_hands = module.MAX_HANDS
        self._normal_feeder_units = module.FEEDER_UNITS
        self._expansion_day = None
        self._normal_seed_batch = module.SEED_BUY_BATCH
        self._seed_expansion_day = None
        self._sale_seed_proceeds = 0
        self._dynamic_herd = []
        self._dynamic_herd_day = None
        self._compound_day = None
        self._compound_extra_plants = 0
        self._compound_target_cap = 0
        self._service_pressure = False
        self._unit_positions = set()
        self._peak_hire_active = False
        self._delivery_day = None
        self._delivery_units = set()
        self._capacity_fast_opponent = False
        self._capacity_profile_active = None
        self._pickup_step = None
        self._pickup_available = {}
        self._pickup_waiters = 0
        self._economic_scheduler.reset()
        self._daily_routes.reset()

    def _keep_task(self, module, task):
        _priority, x, y, operation_data = task
        operation, _item = operation_data
        obs = self._observation
        if os.environ.get("AGENT2_TERMINAL_PRUNE", "0") == "1":
            day = obs["day"]
            if day >= module.LAST_DAY and operation in {
                    "WATER!", "WATER", "FERTILIZE", "CARE", "DIG"}:
                return False
            if day >= module.LAST_DAY - 1 and operation == "CARE":
                return False
            if operation == "DIG" and not any(
                    day + module.LIFESPAN[crop] <= module.LAST_DAY for crop in module.CROPS):
                return False
        if operation == "DIG" and os.environ.get("AGENT2_SKIP_CAP_WEEDS", "0") == "1":
            farm = obs["farms"][obs["player"]]
            standing = sum(
                isinstance(tile, dict) and tile.get("kind") == "PLANT"
                for row in farm["tiles"] for tile in row
            )
            return standing < self._plant_cap(obs["day"])
        if self._service_pressure and operation in {"WATER", "FERTILIZE", "PLANT", "DIG"}:
            return False
        if operation not in ("WATER", "FERTILIZE", "HARVEST"):
            return True
        player = obs["player"]
        farm = obs["farms"][player]
        tile = farm["tiles"][y][x]
        if not isinstance(tile, dict) or tile.get("kind") != "PLANT":
            return True
        capacity_water = self._capacity_water_active()
        slack_water = os.environ.get("AGENT2_SLACK_WATER", "0") == "1"
        if operation == "WATER" and (slack_water or capacity_water):
            if self._water_bonus_pays(module, tile, obs["day"]):
                return True
            if capacity_water:
                return False
            if (
                os.environ.get("AGENT2_SAFE_WATER_UNDERFOOT", "0") == "1"
                and (x, y) in self._unit_positions
            ):
                return True
            cohorts = max(1, int(os.environ.get("AGENT2_SAFE_WATER_COHORTS", "2")))
            if os.environ.get("AGENT2_SAFE_WATER_MODE", "cohort") == "mandatory":
                return False
            cohort = (x + y + int(tile.get("planted_day", 0))) % cohorts
            return obs["day"] % cohorts == cohort
        crop = tile.get("crop")
        if crop not in ("STRAWBERRY", "TOMATO") or not self._is_outer(farm, x, y):
            return True
        if operation == "FERTILIZE":
            return os.environ.get("AGENT2_OUTER_NO_FERTILIZER", "0") != "1"
        if operation == "WATER":
            return os.environ.get("AGENT2_OUTER_SURVIVAL_WATER", "0") != "1"
        if os.environ.get("AGENT2_OUTER_BATCH_HARVEST", "0") != "1":
            return True
        data = module.CROPS[crop]
        age = obs["day"] - tile["planted_day"]
        future = any(production > age for production in module.PRODUCTION_AGES[crop])
        return obs["day"] >= module.LAST_DAY or not future or tile.get("yield_units", 0) >= data["max_yield"]

    @staticmethod
    def _capacity_mode():
        return os.environ.get("AGENT2_CAPACITY_MODE", "money16")

    def _capacity_supported(self):
        minimum = int(os.environ.get(
            "AGENT2_CAPACITY_MIN_TARGET_QUADRANTS", "3"
        ))
        return self.module.MAX_QUADRANTS + 1 >= minimum

    def _capacity_water_active(self):
        return (
            self._capacity_supported()
            and self._capacity_mode() == "money16"
            and self._capacity_profile_active is True
        )

    def _capacity_extra_plants(self, default):
        if not self._capacity_water_active():
            return default
        return int(os.environ.get("AGENT2_CAPACITY_EXTRA_PLANTS", "16"))

    def _service_pressure_active(self, tasks, units):
        if os.environ.get("AGENT2_SERVICE_RESERVE", "0") != "1" or self._observation is None:
            return False
        service = sum(
            task[3][0] in {"FEED!", "FEED", "CARE"}
            for task in tasks
        )
        if service == 0:
            return False
        remaining = max(1, 24 - int(self._observation["hour"])) * max(1, len(units))
        turns_per_task = float(os.environ.get("AGENT2_SERVICE_TURNS_PER_TASK", "2"))
        reserve = int(os.environ.get("AGENT2_SERVICE_FIXED_RESERVE", "0"))
        return remaining <= service * turns_per_task + reserve

    @staticmethod
    def _water_bonus_pays(module, tile, day):
        if os.environ.get("AGENT2_SAFE_WATER_BONUS", "1") != "1":
            return False
        crop = tile.get("crop")
        if crop not in module.CROPS:
            return False
        age = int(day) - int(tile.get("planted_day", day))
        data = module.CROPS[crop]
        if not data["ongoing"]:
            start = (data["max_yield_day"] + 1) // 2
            return (
                start <= age <= data["max_yield_day"]
                and tile.get("yield_units", 0) < data["max_yield"]
            )
        return (
            tile.get("fertilized_until_day", -1) >= day
            and age + 1 in module.PRODUCTION_AGES.get(crop, ())
            and tile.get("yield_units", 0) < data["max_yield"] - 1
        )

    @staticmethod
    def _visible_crop_supply(module, obs, day, days):
        supply = Counter()
        end_day = day + days
        for farm in obs["farms"]:
            for row in farm["tiles"]:
                for tile in row:
                    if not isinstance(tile, dict) or tile.get("kind") != "PLANT":
                        continue
                    crop = tile.get("crop")
                    if crop not in module.CROPS:
                        continue
                    units = int(tile.get("yield_units", 0))
                    planted = int(tile.get("planted_day", day))
                    if crop in module.PRODUCTION_AGES:
                        units += 2 * sum(
                            day < planted + age <= end_day
                            for age in module.PRODUCTION_AGES[crop]
                        )
                    elif planted + module.LIFESPAN[crop] <= end_day:
                        units = max(units, module.EXPECTED_YIELD[crop])
                    supply[crop] += units
        return supply

    def _land_feed_reserve(self, module):
        if self._observation is None:
            return 0.0
        farm = self._observation["farms"][self._observation["player"]]
        animals = sum(
            isinstance(tile, dict) and "animal" in tile
            for row in farm["tiles"] for tile in row
        )
        price = self._observation["market"]["prices"].get("WHEAT", 25)
        days = max(0, int(os.environ.get("AGENT2_EARLY_LAND_FEED_DAYS", "1")))
        return animals * days * price

    @staticmethod
    def _is_outer(farm, x, y):
        size = len(farm["tiles"])
        high = size // 2
        low = high - 1
        distance = min(abs(x - port_x) + abs(y - port_y)
                       for port_x in (low, high) for port_y in (low, high))
        threshold = int(os.environ.get("AGENT2_OUTER_DISTANCE", "3"))
        return distance >= threshold

    def decide(self, obs) -> BaselineDecision:
        if self.module is None:
            self.reset()
        self._captured_tasks = None
        self._sale_seed_proceeds = 0
        self._observation = obs
        try:
            self._set_capacity_profile(obs)
            if os.environ.get("AGENT2_DAILY_ROUTES", "1") == "1":
                self._daily_routes.begin(obs)
            self._set_expansion_settings(obs)
            self._set_scale_routing(obs)
            self._set_top_calendar_settings(obs)
            self._set_compounding_settings(obs)
            self._set_dynamic_herd(obs)
            self._set_peak_hands(obs)
            action = self.module.agent(obs)
            self._apply_top_opening_orders(obs, action)
            self._add_sale_funded_feed(obs, action)
            self._apply_capacity_delivery(obs, action)
            self._add_same_turn_drop_sales(obs, action)
            self._apply_top_land_order(obs, action)
            self._prioritize_hires(action)
            self._record_bundles(obs, action)
            day = int(obs["day"])
            graph = TaskGraph.from_legacy(day, self._captured_tasks or ())
            return BaselineDecision(action, graph)
        finally:
            self._observation = None

    def act(self, obs) -> dict:
        return self.decide(obs).action

    def _record_bundles(self, obs, action):
        player = int(obs["player"])
        farm = obs["farms"][player]
        units = [farm["farmer"], *farm.get("hands", [])]
        operations = [action.get("farmer"), *action.get("hands", [])]
        inactive = {"NORTH", "SOUTH", "EAST", "WEST", "PASS", "PICKUP", "DROP"}
        for unit_index, (position, operation) in enumerate(zip(units, operations)):
            key = (player, unit_index)
            if operation and operation[0] not in inactive:
                self._bundle_positions[key] = tuple(position)
            else:
                self._bundle_positions.pop(key, None)

    def _economic_scheduler_active(self):
        if os.environ.get("AGENT2_ECONOMIC_SCHEDULER", "1") != "1":
            return False
        target_minimum = int(os.environ.get(
            "AGENT2_ECONOMIC_MIN_TARGET_QUADRANTS", "3"
        ))
        if self.module.MAX_QUADRANTS + 1 < target_minimum:
            return False
        minimum = int(os.environ.get("AGENT2_ECONOMIC_MIN_QUADRANTS", "1"))
        farm = self._observation["farms"][self._observation["player"]]
        return len(farm.get("unlocked_quadrants", ["NW"])) >= minimum

    def _set_capacity_profile(self, obs):
        if self._capacity_mode() != "money16":
            return
        day = int(obs["day"])
        if self._capacity_profile_active is not None or day < 3:
            return
        player = int(obs["player"])
        opponent = obs["farms"][1 - player]
        threshold = float(os.environ.get("AGENT2_CAPACITY_DAY3_CASH", "213.5"))
        self._capacity_profile_active = float(opponent["money"]) <= threshold

    def _set_scale_routing(self, obs):
        self.module.FEEDER_UNITS = self._normal_feeder_units
        target_minimum = int(os.environ.get(
            "AGENT2_SCALE_ROUTING_MIN_TARGET_QUADRANTS", "3"
        ))
        if self.module.MAX_QUADRANTS + 1 < target_minimum:
            return
        minimum = int(os.environ.get("AGENT2_SCALE_ROUTING_MIN_QUADRANTS", "1"))
        farm = obs["farms"][obs["player"]]
        if len(farm.get("unlocked_quadrants", ["NW"])) < minimum:
            return
        self.module.FEEDER_UNITS = int(os.environ.get(
            "AGENT2_SCALE_FEEDER_UNITS", "4"
        ))

    @staticmethod
    def _apply_top_opening_orders(obs, action):
        if os.environ.get("AGENT2_TOP_CALENDAR", "0") != "1":
            return
        if int(obs["day"]) != 0 or int(obs["hour"]) != 0:
            return
        action["market"] = [
            ["HIRE"],
            ["HIRE"],
            ["HIRE"],
            ["HIRE"],
            ["BUY_ANIMAL", "COW", 1],
            ["BUY_ANIMAL", "COW", 1],
            ["BUY_ANIMAL", "SHEEP", 1],
            ["BUY_ANIMAL", "SHEEP", 1],
            ["BUY_SEED", "MELON", 5],
            ["BUY_SEED", "WHEAT", 8],
        ]

    def _apply_top_land_order(self, obs, action):
        if os.environ.get("AGENT2_TOP_CALENDAR", "0") != "1":
            return
        day = int(obs["day"])
        if not 4 <= day <= 11:
            return
        farm = obs["farms"][obs["player"]]
        bought = len(farm.get("unlocked_quadrants", ["NW"])) - 1
        if bought >= min(self.module.MAX_QUADRANTS, 2):
            return
        orders = list(action.get("market", []))
        if any(order and order[0] == "BUY_LAND" for order in orders):
            return
        prices = obs["market"]["prices"]
        sells = [order for order in orders if order and order[0] == "SELL"]
        proceeds = sum(order[2] * prices.get(order[1], 0) for order in sells)
        price = self.module.LAND_PRICES[bought]
        reserve = int(os.environ.get("AGENT2_TOP_LAND_CASH_RESERVE", "200"))
        if farm["money"] + proceeds < price + reserve:
            return
        others = [order for order in orders if not order or order[0] != "SELL"]
        action["market"] = sells + [["BUY_LAND"]] + others

    def _prioritize_hires(self, action):
        orders = list(action.get("market", []))
        late_day = int(os.environ.get("AGENT2_LATE_HIRE_FIRST_DAY", "99"))
        release_day = int(os.environ.get("AGENT2_PLANT_CAP_RELEASE_DAY", "18"))
        hire_stop_day = int(os.environ.get(
            "AGENT2_COMPOUNDING_HIRE_STOP_DAY", str(release_day)
        ))
        compound_hires = (
            self._compound_day is not None and self._observation["day"] < hire_stop_day
            and int(os.environ.get("AGENT2_COMPOUNDING_HANDS", "12")) > self._normal_max_hands
        )
        if self._observation["day"] >= late_day or compound_hires or self._peak_hire_active:
            sells = [order for order in orders if order and order[0] == "SELL"]
            feed = [order for order in orders
                    if order and order[:2] == ["BUY_PRODUCT", "WHEAT"]]
            hires = [order for order in orders if order and order[0] == "HIRE"]
            others = [order for order in orders
                      if order and order[0] not in {"SELL", "HIRE"}
                      and order[:2] != ["BUY_PRODUCT", "WHEAT"]]
            orders = sells + feed + hires + others
        if os.environ.get("AGENT2_HIRE_FIRST", "0") == "1" and any(
                order and order[0] == "BUY_LAND" for order in orders):
            sells = [order for order in orders if order and order[0] == "SELL"]
            hires = [order for order in orders if order and order[0] == "HIRE"]
            others = [order for order in orders if order and order[0] not in {"SELL", "HIRE"}]
            orders = sells + hires + others
        action["market"] = orders[:10]
        self.module._remember_market_orders(self._observation["player"], action["market"])

    def _set_peak_hands(self, obs):
        hands = int(os.environ.get("AGENT2_PEAK_HANDS", "0"))
        self._peak_hire_active = False
        if hands <= self._normal_max_hands:
            return
        day = int(obs["day"])
        start = int(os.environ.get("AGENT2_PEAK_HAND_START_DAY", "18"))
        end = int(os.environ.get("AGENT2_PEAK_HAND_END_DAY", "27"))
        if not start <= day <= end:
            return
        farm = obs["farms"][obs["player"]]
        productive = sum(
            isinstance(tile, dict)
            and (tile.get("kind") == "PLANT" or "animal" in tile)
            for row in farm["tiles"] for tile in row
        )
        minimum = int(os.environ.get("AGENT2_PEAK_HAND_MIN_ASSETS", "55"))
        urgent = sum(
            isinstance(tile, dict)
            and (
                tile.get("consecutive_unwatered", 0) >= 1
                or tile.get("consecutive_unfed", 0) >= 1
            )
            for row in farm["tiles"] for tile in row
        )
        urgent_minimum = int(os.environ.get("AGENT2_PEAK_HAND_MIN_URGENT", "99"))
        if productive < minimum and urgent < urgent_minimum:
            return
        self.module.MAX_HANDS = max(self.module.MAX_HANDS, hands)
        self._peak_hire_active = True

    def _add_sale_funded_feed(self, obs, action):
        if os.environ.get("AGENT2_SALE_FUNDED_FEED", "1") != "1" or obs["day"] >= self.module.LAST_DAY:
            return
        farm = obs["farms"][obs["player"]]
        animals = [tile for row in farm["tiles"] for tile in row
                   if isinstance(tile, dict) and "animal" in tile]
        urgent = sum(tile.get("consecutive_unfed", 0) >= 1 for tile in animals)
        urgency = int(os.environ.get("AGENT2_SALE_FEED_URGENCY", "1"))
        orders = list(action.get("market", []))
        sells = [order for order in orders if order and order[0] == "SELL"]
        if urgent < urgency or not sells:
            return
        inventories = obs["private"].get("inventories", [])
        stock = obs["private"].get("shed", {}).get("WHEAT", 0)
        stock += sum(inventory.get("WHEAT", 0) for inventory in inventories)
        if os.environ.get("AGENT2_FEED_ACTION_LEDGER", "0") == "1":
            operations = [action.get("farmer"), *action.get("hands", [])]
            stock -= sum(operation and operation[0] == "FEED" for operation in operations)
        existing = sum(order[2] for order in orders
                       if order and order[:2] == ["BUY_PRODUCT", "WHEAT"])
        feed_days = int(os.environ.get("AGENT2_SALE_FEED_DAYS", str(self.module.FEED_DAYS)))
        short = len(animals) * feed_days - stock - existing
        if short <= 0:
            return
        prices = obs["market"]["prices"]
        proceeds = sum(order[2] * prices.get(order[1], 0) for order in sells)
        wheat_price = max(1, prices.get("WHEAT", 25))
        affordable = int((farm["money"] + proceeds * 0.5) // wheat_price)
        take = min(short, affordable)
        if take <= 0:
            return
        non_sells = [order for order in orders if not order or order[0] != "SELL"]
        action["market"] = sells + [["BUY_PRODUCT", "WHEAT", take]] + non_sells

    def _add_same_turn_drop_sales(self, obs, action):
        if os.environ.get("AGENT2_SAME_TURN_DROP_SELL", "1") != "1":
            return
        minimum = int(os.environ.get("AGENT2_CAPACITY_MIN_TARGET_QUADRANTS", "3"))
        if self.module.MAX_QUADRANTS + 1 < minimum:
            return
        farm = obs["farms"][obs["player"]]
        units = [farm["farmer"], *farm.get("hands", [])]
        operations = [action.get("farmer"), *action.get("hands", [])]
        inventories = obs["private"].get("inventories", [])
        pending = Counter()
        for index, (position, operation) in enumerate(zip(units, operations)):
            if not operation or operation[0] != "DROP":
                continue
            if not self.module._is_shed_adjacent(position, len(farm["tiles"])):
                continue
            inventory = inventories[index] if index < len(inventories) else {}
            for item, amount in inventory.items():
                if item in self.module.MARKET_PARAMS and item not in {"WHEAT", "FERTILIZER"}:
                    pending[item] += amount
        if not pending:
            return
        orders = []
        for order in action.get("market", []):
            if order and order[0] == "SELL" and order[1] in pending:
                order = list(order)
                order[2] += pending.pop(order[1])
            orders.append(order)
        added = [["SELL", item, amount] for item, amount in sorted(pending.items())]
        sells = [order for order in orders if order and order[0] == "SELL"]
        others = [order for order in orders if not order or order[0] != "SELL"]
        action["market"] = sells + added + others

    def _apply_capacity_delivery(self, obs, action):
        if os.environ.get("AGENT2_CAPACITY_DELIVERY", "1") != "1":
            return
        minimum = int(os.environ.get("AGENT2_CAPACITY_MIN_TARGET_QUADRANTS", "3"))
        if self.module.MAX_QUADRANTS + 1 < minimum:
            return
        day = int(obs["day"])
        hour = int(obs["hour"])
        if day != self._delivery_day:
            self._delivery_day = day
            self._delivery_units = set()
        farm = obs["farms"][obs["player"]]
        detection_day = int(os.environ.get("AGENT2_ECONOMIC_FAST_OPPONENT_DAY", "9"))
        crop_threshold = int(os.environ.get("AGENT2_CAPACITY_FAST_CROPS", "0"))
        if crop_threshold > 0 and day <= detection_day:
            opponent = obs["farms"][1 - int(obs["player"])]
            crops = sum(
                isinstance(tile, dict) and tile.get("kind") == "PLANT"
                for row in opponent["tiles"] for tile in row
            )
            self._capacity_fast_opponent = self._capacity_fast_opponent or crops >= crop_threshold
        if hour < int(os.environ.get("AGENT2_CAPACITY_DELIVERY_HOUR", "17")):
            return
        units = [farm["farmer"], *farm.get("hands", [])]
        inventories = obs["private"].get("inventories", [])
        shed = dict(obs["private"].get("shed", {}))
        for order in action.get("market", [])[:10]:
            if not order or order[0] != "SELL" or len(order) < 3:
                continue
            item = order[1]
            shed[item] = max(0, shed.get(item, 0) - int(order[2]))
        excluded = {"WHEAT", "FERTILIZER"}
        saleable = {
            index: sum(
                amount for item, amount in inventory.items()
                if item in self.module.MARKET_PARAMS and item not in excluded
            )
            for index, inventory in enumerate(inventories)
        }
        self._delivery_units = {
            index for index in self._delivery_units
            if index < len(inventories) and saleable.get(index, 0) > 0
        }
        target = int(os.environ.get("AGENT2_CAPACITY_DELIVERY_TARGET", "85"))
        slow_target = int(os.environ.get("AGENT2_CAPACITY_SLOW_TARGET", str(target)))
        fast_opponent = (
            self._capacity_fast_opponent
            if crop_threshold > 0
            else self._economic_scheduler.fast_opponent
        )
        urgent_limit = int(os.environ.get("AGENT2_CAPACITY_URGENT_LIMIT", "-1"))
        if urgent_limit >= 0:
            urgent = sum(task[0] == 0 for task in (self._captured_tasks or ()))
            fast_opponent = urgent > urgent_limit
        if day >= detection_day and not fast_opponent:
            target = slow_target
        total = sum(shed.values()) + sum(
            sum(inventory.values()) for inventory in inventories
        )
        need = max(0, total - target) - sum(
            saleable.get(index, 0) for index in self._delivery_units
        )
        size = len(farm["tiles"])
        high = size // 2
        low = high - 1
        ports = [
            (x, y) for x, y in ((low, low), (high, low), (low, high), (high, high))
            if farm["tiles"][y][x] != "LOCKED"
        ]
        operations = [action.get("farmer"), *action.get("hands", [])]
        pickup_minimum = int(os.environ.get(
            "AGENT2_EXACT_PICKUP_MIN_TARGET_QUADRANTS", "3"
        ))
        pickup_start = int(os.environ.get("AGENT2_EXACT_PICKUP_START_DAY", "18"))
        pickup_items = set(filter(None, os.environ.get(
            "AGENT2_EXACT_PICKUP_ITEMS", "WHEAT,FERTILIZER"
        ).split(",")))
        protect_pickups = (
            os.environ.get("AGENT2_EXACT_PICKUP_RESERVATION", "1") == "1"
            and self.module.MAX_QUADRANTS + 1 >= pickup_minimum
            and day >= pickup_start
        )
        protected_delivery_units = {
            index for index, unit_operation in enumerate(operations)
            if (
                protect_pickups
                and unit_operation
                and unit_operation[0] == "PICKUP"
                and unit_operation[1] in pickup_items
            )
        }
        restored_delivery_units = self._delivery_units & protected_delivery_units
        self._delivery_units -= restored_delivery_units
        need += sum(saleable.get(index, 0) for index in restored_delivery_units)
        candidates = []
        prices = obs["market"]["prices"]
        for index, position in enumerate(units):
            if index in self._delivery_units or saleable.get(index, 0) <= 0:
                continue
            if index in protected_delivery_units:
                continue
            distance = min(
                abs(position[0] - port[0]) + abs(position[1] - port[1])
                for port in ports
            )
            if hour + distance >= 24:
                continue
            value = sum(
                prices.get(item, 0) * amount
                for item, amount in inventories[index].items()
                if item in self.module.MARKET_PARAMS and item not in excluded
            )
            assigned = self._economic_scheduler.assignments.get(index)
            task = (
                self._captured_tasks[assigned]
                if assigned is not None and self._captured_tasks
                and assigned < len(self._captured_tasks)
                else None
            )
            operation = task[3][0] if task else None
            protect = (
                os.environ.get("AGENT2_CAPACITY_PROTECT_SERVICE", "0") == "1"
                and operation in {"WATER!", "FEED!", "FEED", "CARE"}
            )
            candidates.append((not protect, value / max(1, distance + 1), saleable[index], -index))
        for _unprotected, _rate, amount, negative_index in sorted(candidates, reverse=True):
            if need <= 0:
                break
            index = -negative_index
            self._delivery_units.add(index)
            need -= amount
        for index in self._delivery_units:
            position = units[index]
            port = min(
                ports,
                key=lambda point: (
                    abs(position[0] - point[0]) + abs(position[1] - point[1]),
                    point,
                ),
            )
            operations[index] = (
                ["DROP"] if tuple(position) == port
                else self.module._step_toward(position, port)
            )
        action["farmer"] = operations[0]
        action["hands"] = operations[1:]

    def _select_specialists(self, tasks, units, inventories):
        count = int(os.environ.get("AGENT2_ANIMAL_SPECIALISTS", "0"))
        targets = [(x, y) for task in tasks if self._is_animal_task(task) for x, y in [(task[1], task[2])]]
        if count <= 0 or not targets:
            self._specialists = set()
            return
        ranked = sorted(
            range(len(units)),
            key=lambda index: (
                0 if index < len(inventories) and inventories[index].get("WHEAT", 0) > 0 else 1,
                min(abs(units[index][0] - x) + abs(units[index][1] - y) for x, y in targets),
                index,
            ),
        )
        self._specialists = set(ranked[:count])

    def _production_feed_choice(self, module, candidates, chosen):
        if os.environ.get("AGENT2_PRODUCTION_FEED", "0") != "1":
            return chosen
        selected = next((candidate for candidate in candidates if candidate[0] == chosen), None)
        if selected is None or selected[4][0] not in {"FEED", "FEED!"}:
            return chosen
        obs = self._observation
        farm = obs["farms"][obs["player"]]
        eligible = [
            candidate for candidate in candidates
            if candidate[4][0] in {"FEED", "FEED!"}
            and candidate[1] == selected[1]
            and candidate[-1] == selected[-1]
        ]

        def value(candidate):
            tile = farm["tiles"][candidate[3]][candidate[2]]
            produces = obs["day"] + 1 in module._animal_production_days(tile)
            product = module.ANIMALS[tile["animal"]]["product"]
            price = obs["market"]["prices"].get(product, 0)
            return produces, tile.get("pending_care_bonus", 0) * price, price, -candidate[6]

        best = max(eligible, key=value, default=selected)
        return best[0] if value(best) > value(selected) else chosen

    def _is_animal_task(self, task):
        if len(task) > 4:
            x, y, operation_data = task[2], task[3], task[4]
        else:
            _priority, x, y, operation_data = task
        operation = operation_data[0]
        if operation in {"FEED!", "FEED", "CARE", "COLLECT_FERTILIZER", "PLACE", "BUILD"}:
            return True
        if operation != "HARVEST":
            return False
        obs = self._observation
        tile = obs["farms"][obs["player"]]["tiles"][y][x]
        return isinstance(tile, dict) and "animal" in tile

    @staticmethod
    def _base_plant_cap(day):
        plant_cap = int(os.environ.get("AGENT2_PLANT_CAP", "42"))
        ramp = int(os.environ.get("AGENT2_PLANT_CAP_RAMP", "0"))
        if ramp > 0:
            start = int(os.environ.get("AGENT2_PLANT_CAP_RAMP_DAY", "18"))
            target = int(os.environ.get("AGENT2_PLANT_CAP_RAMP_TARGET", "63"))
            growth = max(0, day - start + 1) * ramp
            plant_cap = min(target, plant_cap + growth)
        else:
            release_day = int(os.environ.get("AGENT2_PLANT_CAP_RELEASE_DAY", "18"))
            if plant_cap > 0 and day >= release_day:
                plant_cap = int(os.environ.get("AGENT2_PLANT_CAP_RELEASE", "48"))
            final_day = int(os.environ.get("AGENT2_PLANT_CAP_FINAL_DAY", "99"))
            if plant_cap > 0 and day >= final_day:
                plant_cap = int(os.environ.get("AGENT2_PLANT_CAP_FINAL", "0"))
        return plant_cap

    @staticmethod
    def _top_calendar_target(day):
        if day <= 5:
            return 20
        if day <= 8:
            return 25
        if day <= 11:
            return 42
        if day <= 17:
            return 58
        if day <= 27:
            return 55
        return 0

    @staticmethod
    def _top_calendar_mix(day):
        if day <= 5:
            return {"WHEAT": 10, "MELON": 10}
        if day <= 8:
            return {"WHEAT": 11, "MELON": 11, "STRAWBERRY": 3}
        if day <= 11:
            return {"WHEAT": 12, "MELON": 11, "STRAWBERRY": 19}
        if day <= 17:
            return {"WHEAT": 18, "MELON": 8, "STRAWBERRY": 30, "TOMATO": 2}
        if day <= 23:
            return {"WHEAT": 25, "MELON": 2, "STRAWBERRY": 27, "TOMATO": 1}
        return {"WHEAT": 36, "CARROT": 4, "STRAWBERRY": 15}

    @staticmethod
    def _top_herd_target(day):
        if day <= 5:
            return int(os.environ.get("AGENT2_TOP_HERD_INITIAL", "5"))
        if day <= 8:
            return int(os.environ.get("AGENT2_TOP_HERD_EARLY", "6"))
        if day <= 11:
            return int(os.environ.get("AGENT2_TOP_HERD_EXPANSION", "10"))
        if day <= 14:
            return int(os.environ.get("AGENT2_TOP_HERD_MIDDLE", "14"))
        return int(os.environ.get("AGENT2_TOP_HERD_FINAL", "16"))

    def _apply_top_calendar(
            self, module, result, tiles, day, inventory, shops, board_size):
        if os.environ.get("AGENT2_TOP_CALENDAR", "0") != "1":
            return
        if day > int(os.environ.get("AGENT2_TOP_CALENDAR_LAST_DAY", "27")):
            return
        target = self._top_calendar_target(day)
        owned = len(tiles)
        if owned >= 75 and day >= 9:
            target = max(target, 58)
        elif owned >= 50 and day >= 5:
            target = max(target, 42)
        if target <= 0:
            return
        tile_by_position = {(x, y): tile for x, y, tile in tiles}
        current = Counter(
            tile["crop"]
            for tile in tile_by_position.values()
            if isinstance(tile, dict) and tile.get("kind") == "PLANT"
        )
        needed = max(0, target - sum(current.values()))
        planned_positions = [
            position for position, crop in result.items() if crop in module.CROPS
        ]
        for position in planned_positions:
            result[position] = None
        if needed == 0:
            return
        middle = board_size // 2
        ports = (
            (middle - 1, middle - 1),
            (middle, middle - 1),
            (middle - 1, middle),
            (middle, middle),
        )
        positions = list(dict.fromkeys(planned_positions + [
            position for position, tile in tile_by_position.items()
            if tile is None and result.get(position) is None
        ]))
        positions.sort(key=lambda position: (
            min(abs(position[0] - x) + abs(position[1] - y) for x, y in ports),
            position,
        ))
        desired = self._top_calendar_mix(day)
        eligible = [
            crop for crop in desired
            if day + module.LIFESPAN[crop] <= module.LAST_DAY
        ]
        projected = {
            crop: module._projected_inventory(
                inventory, shops, day, module.LIFESPAN[crop]
            ).get(crop, module.MARKET_I0)
            for crop in eligible
        }
        for position in positions[:needed]:
            deficits = [crop for crop in eligible if current[crop] < desired[crop]]
            if deficits:
                crop = max(deficits, key=lambda item: (
                    desired[item] - current[item],
                    module._crop_value(item, projected, day),
                ))
            elif eligible:
                crop = max(eligible, key=lambda item: module._crop_value(item, projected, day))
            else:
                break
            result[position] = crop
            current[crop] += 1
            projected[crop] += module._effective_yield(crop)

    def _plant_cap(self, day):
        plant_cap = self._base_plant_cap(day)
        last_start_day = int(os.environ.get("AGENT2_COMPOUNDING_LAST_START_DAY", "13"))
        if (plant_cap > 0 and self._compound_day is not None
                and day <= last_start_day):
            plant_cap = max(plant_cap, self._compound_target_cap)
        return plant_cap

    def _set_compounding_settings(self, obs):
        if os.environ.get("AGENT2_COMPOUNDING", "1") != "1":
            return
        module = self.module
        day = int(obs["day"])
        extra_plants = self._capacity_extra_plants(
            int(os.environ.get("AGENT2_COMPOUNDING_EXTRA_PLANTS", "12"))
        )
        hands = int(os.environ.get("AGENT2_COMPOUNDING_HANDS", "12"))
        release_day = int(os.environ.get("AGENT2_PLANT_CAP_RELEASE_DAY", "18"))
        hire_stop_day = int(os.environ.get(
            "AGENT2_COMPOUNDING_HIRE_STOP_DAY", str(release_day)
        ))
        if self._compound_day is None:
            start_day = int(os.environ.get("AGENT2_COMPOUNDING_START_DAY", "11"))
            last_start_day = int(os.environ.get("AGENT2_COMPOUNDING_LAST_START_DAY", "13"))
            farm = obs["farms"][obs["player"]]
            base_cap = self._base_plant_cap(day)
            standing = sum(
                isinstance(tile, dict) and tile.get("kind") == "PLANT"
                for row in farm["tiles"] for tile in row
            )
            ready = (
                start_day <= day <= last_start_day
                and len(farm.get("unlocked_quadrants", ["NW"])) >= 3
                and standing >= max(0, base_cap - 3)
            )
            crop = os.environ.get("AGENT2_COMPOUNDING_CROP", "WHEAT")
            crop_data = module.CROPS.get(crop)
            seed_reserve = extra_plants * (crop_data["seed"] if crop_data else 0)
            wage = (
                float(os.environ.get("AGENT2_COMPOUNDING_DAILY_WAGE", "233"))
                if hands > self._normal_max_hands else 0.0
            )
            reserve_days = int(os.environ.get("AGENT2_COMPOUNDING_WAGE_RESERVE_DAYS", "2"))
            cash_required = module.MIN_CASH + seed_reserve + wage * reserve_days
            margin = self._compounding_margin(
                module, obs, crop, extra_plants, wage, release_day, hire_stop_day
            )
            minimum_margin = float(os.environ.get("AGENT2_COMPOUNDING_MIN_MARGIN", "0"))
            forced = os.environ.get("AGENT2_COMPOUNDING_FORCE", "0") == "1"
            if ready and farm["money"] >= cash_required and (forced or margin > minimum_margin):
                self._compound_day = day
                self._compound_extra_plants = extra_plants
                self._compound_target_cap = base_cap + extra_plants
        if self._compound_day is not None and day < hire_stop_day:
            module.MAX_HANDS = max(module.MAX_HANDS, hands)

    @staticmethod
    def _compounding_margin(
            module, obs, crop, extra_plants, daily_wage, release_day, hire_stop_day):
        day = int(obs["day"])
        if crop not in module.CROPS or day + module.LIFESPAN[crop] > module.LAST_DAY:
            return float("-inf")
        data = module.CROPS[crop]
        if not data["ongoing"]:
            units = module._effective_yield(crop)
        else:
            early = sum(day + age <= module.LAST_DAY for age in module.PRODUCTION_AGES[crop])
            delayed = sum(
                release_day + age <= module.LAST_DAY
                for age in module.PRODUCTION_AGES[crop]
            )
            per_production = module._effective_yield(crop) / len(module.PRODUCTION_AGES[crop])
            units = max(0, round((early - delayed) * per_production))
        horizon = max(1, module.LAST_DAY - day)
        inventory = module._projected_inventory(
            obs["market"]["inventory"], obs["town"]["unlocked_shops"], day, horizon
        ).get(crop, module.MARKET_I0)
        total_units = units * extra_plants
        revenue = module._sale_revenue(crop, inventory, total_units)
        wage_days = max(0, hire_stop_day - day)
        return revenue - data["seed"] * extra_plants - daily_wage * wage_days

    def _set_dynamic_herd(self, obs):
        if os.environ.get("AGENT2_DYNAMIC_HERD", "1") != "1":
            return
        module = self.module
        module._market_params = obs["market"].get("params")
        day = int(obs["day"])
        release_cap = int(os.environ.get("AGENT2_PLANT_CAP_RELEASE", "48"))
        work_budget = float(os.environ.get("AGENT2_DAILY_WORK_BUDGET", "90"))
        top_calendar = os.environ.get("AGENT2_TOP_CALENDAR", "0") == "1"
        if top_calendar:
            release_cap = int(os.environ.get("AGENT2_TOP_PLANT_TARGET", "58"))
            work_budget = float(os.environ.get("AGENT2_TOP_WORK_BUDGET", "103"))
        work_per_animal = float(os.environ.get("AGENT2_ANIMAL_WORK", "3"))
        work_limit = max(0, int((work_budget - release_cap) // work_per_animal))
        if (
            os.environ.get("AGENT2_ADAPTIVE_HERD_CAP", "0") == "1"
            and os.environ.get("AGENT2_SLACK_WATER", "0") == "1"
        ):
            saved_water = release_cap * float(os.environ.get(
                "AGENT2_SLACK_WATER_SAVINGS", "0.25"
            ))
            extra_work = float(os.environ.get("AGENT2_EXTRA_ANIMAL_WORK", "6"))
            if extra_work > 0:
                work_limit += max(0, int(saved_water // extra_work))
        herd_limit = min(int(os.environ.get(
            "AGENT2_DYNAMIC_HERD_MAX", "16" if top_calendar else "14"
        )), work_limit)
        if top_calendar:
            herd_limit = min(herd_limit, self._top_herd_target(day))
        self._dynamic_herd = self._owned_animals(module, obs)
        additions = int(os.environ.get("AGENT2_DYNAMIC_HERD_ADD_PER_DAY", "99"))
        minimum = min(int(os.environ.get(
            "AGENT2_DYNAMIC_HERD_MIN",
            str(self._top_herd_target(day)) if top_calendar else "12",
        )), herd_limit)
        threshold = float(os.environ.get("AGENT2_ANIMAL_MARGIN", "0"))
        allowed = [
            animal for animal in os.environ.get(
                "AGENT2_DYNAMIC_ANIMALS", "COW,SHEEP,GOOSE"
            ).split(",")
            if animal in module.ANIMALS
        ]
        for _index in range(additions):
            if len(self._dynamic_herd) >= herd_limit or not allowed:
                break
            counts = Counter(self._dynamic_herd)
            margins = {
                animal: self._animal_margin(module, obs, animal, counts)
                for animal in allowed
            }
            goose_threshold = float(os.environ.get("AGENT2_GOOSE_MARGIN", "0"))
            viable = [
                animal for animal in allowed
                if math.isfinite(margins[animal])
                and (animal != "GOOSE" or margins[animal] > goose_threshold)
            ]
            if not viable:
                break
            cow_floor = int(os.environ.get("AGENT2_AGE_AWARE_COW_FLOOR", "0"))
            if "COW" in viable and counts["COW"] < cow_floor:
                animal = "COW"
            else:
                animal = max(viable, key=margins.get)
            if len(self._dynamic_herd) >= minimum and margins[animal] <= threshold:
                break
            self._dynamic_herd.append(animal)
        self._dynamic_herd_day = day
        counts = Counter(self._dynamic_herd)
        module.HERD_SPEC = ",".join(
            f"{animal}:{counts[animal]}" for animal in module.ANIMALS if counts[animal]
        )

    @staticmethod
    def _owned_animals(module, obs):
        farm = obs["farms"][obs["player"]]
        owned = [
            tile["animal"]
            for row in farm["tiles"]
            for tile in row
            if isinstance(tile, dict) and tile.get("animal") in module.ANIMALS
        ]
        private = obs["private"]
        stores = [private["shed"], *private["inventories"]]
        for store in stores:
            for animal in module.ANIMALS:
                owned.extend([animal] * int(store.get(animal, 0)))
        return owned

    def _animal_margin(self, module, obs, animal, counts):
        day = int(obs["day"])
        placed_day = day + int(os.environ.get("AGENT2_ANIMAL_PLACEMENT_DAYS", "2"))
        data = module.ANIMALS[animal]
        productions = list(range(
            placed_day + data["first_yield_day"],
            module.LAST_DAY + 1,
            data["interval"],
        ))
        if not productions:
            return float("-inf")
        last_production = productions[-1]
        service_days = max(0, last_production - placed_day)
        units = len(productions) + service_days
        horizon = max(1, last_production - day)
        market = obs["market"]
        shops = obs["town"]["unlocked_shops"]
        projected = module._projected_inventory(market["inventory"], shops, day, horizon)
        product = data["product"]
        realization = float(os.environ.get(
            f"AGENT2_{animal}_REALIZATION", {"GOOSE": "0.35", "COW": "0.8", "SHEEP": "0.65"}[animal]
        ))
        units = max(1, round(units * realization))
        if os.environ.get("AGENT2_AGE_AWARE_HERD", "1") == "1":
            existing_realization = float(os.environ.get(
                f"AGENT2_EXISTING_{animal}_REALIZATION", str(realization)
            ))
            existing_units = self._existing_product_units(
                module, obs, animal, counts, units, existing_realization,
            )
            saturation = os.environ.get("AGENT2_AGE_AWARE_SATURATION", "stockless")
            if saturation in {"stockless", "overlap"}:
                existing_units = self._saturation_product_units(
                    module, obs, animal, counts, units, existing_realization, saturation,
                )
        else:
            existing_units = counts[animal] * units
        product_inventory = projected.get(product, module.MARKET_I0) + existing_units
        if (os.environ.get("AGENT2_PRIVATE_PRODUCT_STOCK", "0") == "1"
                and os.environ.get("AGENT2_AGE_AWARE_SATURATION", "stockless") == "full"):
            stores = [obs["private"]["shed"], *obs["private"]["inventories"]]
            product_inventory += sum(int(store.get(product, 0)) for store in stores)
        product_revenue = module._sale_revenue(product, product_inventory, units)
        herd_size = sum(counts.values())
        fertilizer_inventory = projected.get("FERTILIZER", module.MARKET_I0)
        fertilizer_units = max(1, round(
            service_days * float(os.environ.get("AGENT2_FERTILIZER_REALIZATION", "0.4"))
        ))
        fertilizer_inventory += herd_size * fertilizer_units
        fertilizer_revenue = module._sale_revenue(
            "FERTILIZER", fertilizer_inventory, fertilizer_units,
        )
        wheat_price = max(1, market["prices"].get("WHEAT", 25))
        feed_cost = wheat_price * service_days
        primitive_work = service_days * 3 + len(productions) + 3
        work_price = float(os.environ.get("AGENT2_ANIMAL_WORK_PRICE", "15"))
        return (
            product_revenue
            + fertilizer_revenue
            - data["cost"]
            - feed_cost
            - primitive_work * work_price
        )

    @staticmethod
    def _existing_product_units(
            module, obs, animal, counts, candidate_units, realization):
        farm = obs["farms"][obs["player"]]
        day = int(obs["day"])
        placed_units = 0
        placed_count = 0
        for row in farm["tiles"]:
            for tile in row:
                if not isinstance(tile, dict) or tile.get("animal") != animal:
                    continue
                placed_count += 1
                productions = [
                    production for production in module._animal_production_days(tile)
                    if day + 1 <= production <= module.LAST_DAY
                ]
                pending = int(tile.get("pending_care_bonus", 0)) if productions else 0
                service_days = max(0, productions[-1] - day) if productions else 0
                future_units = len(productions) + service_days
                placed_units += int(tile.get("yield_units", 0)) + pending
                placed_units += max(0, round(future_units * realization))
        stores = [obs["private"]["shed"], *obs["private"]["inventories"]]
        held_count = sum(int(store.get(animal, 0)) for store in stores)
        modeled_count = max(0, counts[animal] - placed_count - held_count)
        return placed_units + (held_count + modeled_count) * candidate_units

    @staticmethod
    def _saturation_product_units(
            module, obs, animal, counts, candidate_units, realization, mode):
        farm = obs["farms"][obs["player"]]
        day = int(obs["day"])
        data = module.ANIMALS[animal]
        placement_days = int(os.environ.get("AGENT2_ANIMAL_PLACEMENT_DAYS", "2"))
        cutoff = day + placement_days + data["first_yield_day"]
        placed_units = 0
        placed_count = 0
        for row in farm["tiles"]:
            for tile in row:
                if not isinstance(tile, dict) or tile.get("animal") != animal:
                    continue
                placed_count += 1
                productions = [
                    production for production in module._animal_production_days(tile)
                    if day + 1 <= production <= module.LAST_DAY
                ]
                pending = int(tile.get("pending_care_bonus", 0)) if productions else 0
                if mode == "overlap":
                    productions = [production for production in productions if production >= cutoff]
                    pending = 0
                    service_start = max(day, cutoff)
                else:
                    service_start = day
                service_days = max(0, productions[-1] - service_start) if productions else 0
                future_units = len(productions) + service_days
                placed_units += pending + max(0, round(future_units * realization))
        stores = [obs["private"]["shed"], *obs["private"]["inventories"]]
        held_count = sum(int(store.get(animal, 0)) for store in stores)
        modeled_count = max(0, counts[animal] - placed_count - held_count)
        return placed_units + (held_count + modeled_count) * candidate_units

    def _set_expansion_settings(self, obs):
        surge_hands = int(os.environ.get("AGENT2_EXPANSION_HANDS", "0"))
        self.module.MAX_HANDS = self._normal_max_hands
        farm = obs["farms"][obs["player"]]
        empty_tiles = sum(tile is None for row in farm["tiles"] for tile in row)
        if surge_hands > self._normal_max_hands and self.module._land_orders(
                farm, obs["day"], empty_tiles):
            self._expansion_day = obs["day"]
        duration = int(os.environ.get("AGENT2_EXPANSION_HAND_DAYS", "2"))
        if self._expansion_day is not None and 0 <= obs["day"] - self._expansion_day < duration:
            self.module.MAX_HANDS = surge_hands
        self.module.SEED_BUY_BATCH = self._normal_seed_batch
        seed_batch = int(os.environ.get("AGENT2_EXPANSION_SEED_BATCH", "0"))
        if seed_batch <= self._normal_seed_batch:
            return
        if len(farm.get("unlocked_quadrants", ["NW"])) >= 3 and self._seed_expansion_day is None:
            self._seed_expansion_day = obs["day"]
        seed_days = int(os.environ.get("AGENT2_EXPANSION_SEED_DAYS", "2"))
        if (self._seed_expansion_day is not None
                and 0 <= obs["day"] - self._seed_expansion_day < seed_days):
            self.module.SEED_BUY_BATCH = seed_batch

    def _set_top_calendar_settings(self, obs):
        if os.environ.get("AGENT2_TOP_CALENDAR", "0") != "1":
            return
        day = int(obs["day"])
        if day <= 5:
            batch = int(os.environ.get("AGENT2_TOP_SEED_BATCH_EARLY", "8"))
        elif day <= 12:
            batch = int(os.environ.get("AGENT2_TOP_SEED_BATCH_EXPANSION", "14"))
        else:
            batch = int(os.environ.get("AGENT2_TOP_SEED_BATCH_LATE", "6"))
        self.module.SEED_BUY_BATCH = max(self.module.SEED_BUY_BATCH, batch)
