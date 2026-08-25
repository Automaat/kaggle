import collections
import copy
import math
import statistics


MOVES = {"NORTH", "SOUTH", "EAST", "WEST"}
OVERHEAD = {"PICKUP", "DROP"}
PRODUCTS = {
    "WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON",
    "EGG", "MILK", "WOOL", "FERTILIZER",
}
ANIMAL_PRODUCTS = {"GOOSE": "EGG", "COW": "MILK", "SHEEP": "WOOL"}
ANIMALS = {
    "GOOSE": {"first": 4, "interval": 1, "maximum": 4},
    "COW": {"first": 8, "interval": 2, "maximum": 6},
    "SHEEP": {"first": 6, "interval": 3, "maximum": 6},
}
CROPS = {
    "WHEAT": {
        "seed": 10, "first": 2, "last": 4, "expected": 4,
        "maximum": 6, "ongoing": False,
    },
    "CARROT": {
        "seed": 20, "first": 2, "last": 3, "expected": 3,
        "maximum": 4, "ongoing": False,
    },
    "TOMATO": {
        "seed": 50, "first": 8, "last": 8, "expected": 4,
        "maximum": 4, "interval": 1, "ongoing": True,
    },
    "STRAWBERRY": {
        "seed": 100, "first": 10, "last": 10, "expected": 4,
        "maximum": 4, "interval": 2, "ongoing": True,
    },
    "MELON": {
        "seed": 80, "first": 10, "last": 12, "expected": 6,
        "maximum": 6, "ongoing": False,
    },
}
MAX_ORDERS = 10
TURNS_PER_DAY = 24


def _tile_items(farm):
    for y, row in enumerate(farm["tiles"]):
        for x, tile in enumerate(row):
            if tile != "LOCKED":
                yield (x, y), tile


def _occupant(tile):
    if not isinstance(tile, dict):
        return "EMPTY"
    if "animal" in tile:
        return tile["animal"]
    if tile.get("kind") == "PLANT":
        return tile.get("crop", "PLANT")
    return tile.get("kind", "EMPTY")


def _same_plant(first, second):
    return (
        isinstance(first, dict)
        and isinstance(second, dict)
        and first.get("kind") == "PLANT"
        and second.get("kind") == "PLANT"
        and first.get("crop") == second.get("crop")
        and first.get("planted_day") == second.get("planted_day")
    )


def _same_animal(first, second):
    return (
        isinstance(first, dict)
        and isinstance(second, dict)
        and first.get("animal") is not None
        and first.get("animal") == second.get("animal")
        and first.get("placed_day") == second.get("placed_day")
    )


def _private_totals(observation, key):
    private = observation.get("private", {})
    stores = [private.get(key, {})]
    total = collections.Counter()
    for store in stores:
        for item, amount in store.items():
            if isinstance(amount, (int, float)):
                total[item] += amount
    return total


def _inventory_totals(observation):
    total = collections.Counter()
    for inventory in observation.get("private", {}).get("inventories", []):
        for item, amount in inventory.items():
            if isinstance(amount, (int, float)):
                total[item] += amount
    return total


def _unit_operations(observation, action):
    farm = observation["farms"][observation["player"]]
    positions = [farm["farmer"], *farm.get("hands", [])]
    operations = [action.get("farmer", ["PASS"]), *action.get("hands", [])]
    if len(operations) < len(positions):
        operations.extend([["PASS"]] * (len(positions) - len(operations)))
    return [
        (index, tuple(position), operation if operation else ["PASS"])
        for index, (position, operation) in enumerate(zip(positions, operations))
    ]


def _action_effects(observation, action, shed_capacity=100):
    farm = observation["farms"][observation["player"]]
    tiles = {
        position: copy.deepcopy(tile)
        for position, tile in _tile_items(farm)
    }
    inventories = copy.deepcopy(
        observation.get("private", {}).get("inventories", [])
    )
    shed = copy.deepcopy(observation.get("private", {}).get("shed", {}))
    seeds = copy.deepcopy(observation.get("private", {}).get("seeds", {}))
    positions = [farm["farmer"], *farm.get("hands", [])]
    while len(inventories) < len(positions):
        inventories.append({})
    successes = {}
    discarded = collections.Counter()
    day = int(observation["day"])
    half = len(farm["tiles"]) // 2
    shed_access = {
        (half - 1, half - 1), (half, half - 1),
        (half - 1, half), (half, half),
    }
    unit_operations = _unit_operations(observation, action)
    plant_demand = collections.Counter(
        operation[1] for _index, _position, operation in unit_operations
        if len(operation) >= 2 and operation[0] == "PLANT"
    )
    blocked_crops = {
        crop for crop, demand in plant_demand.items()
        if demand > seeds.get(crop, 0)
    }
    for index, position, operation in unit_operations:
        name = operation[0]
        tile = tiles.get(position, "LOCKED")
        inventory = inventories[index]
        units = 0
        if name == "PLANT" and len(operation) >= 2:
            crop_name = operation[1]
            if (
                tile is None
                and crop_name in CROPS
                and crop_name not in blocked_crops
                and seeds.get(crop_name, 0) > 0
            ):
                crop = CROPS[crop_name]
                seeds[crop_name] -= 1
                tiles[position] = {
                    "kind": "PLANT",
                    "crop": crop_name,
                    "planted_day": day,
                    "watered_today": False,
                    "consecutive_unwatered": 1,
                    "yield_units": 0 if crop["ongoing"] else 1,
                    "max_lifespan_step": (
                        -1 if crop["ongoing"]
                        else (day + crop["last"] + 1) * TURNS_PER_DAY
                    ),
                    "fertilized_until_day": -1,
                }
                successes[index] = (position, name, 1)
        elif name == "WATER":
            if isinstance(tile, dict) and tile.get("kind") == "PLANT" and not tile.get(
                "watered_today", False
            ):
                tile["watered_today"] = True
                crop = CROPS[tile["crop"]]
                age = day - int(tile.get("planted_day", 0))
                window_start = (crop["last"] + 1) // 2
                if not crop["ongoing"] and window_start <= age <= crop["last"]:
                    bonus = 2 if tile.get("fertilized_until_day", -1) >= day else 1
                    before_units = tile.get("yield_units", 0)
                    tile["yield_units"] = min(
                        crop["maximum"], before_units + bonus
                    )
                    units = tile["yield_units"] - before_units
                successes[index] = (position, name, units)
        elif name == "HARVEST":
            held = tile.get("yield_units", 0) if isinstance(tile, dict) else 0
            if held > 0 and isinstance(tile, dict):
                if tile.get("kind") == "PLANT":
                    crop = CROPS[tile["crop"]]
                    age = day - int(tile.get("planted_day", 0))
                    if age >= crop["first"]:
                        units = held
                        inventory[tile["crop"]] = inventory.get(tile["crop"], 0) + units
                        if crop["ongoing"]:
                            tile["yield_units"] = 0
                        else:
                            tiles[position] = None
                        successes[index] = (position, name, units)
                elif "animal" in tile:
                    units = held
                    product = ANIMAL_PRODUCTS[tile["animal"]]
                    inventory[product] = inventory.get(product, 0) + units
                    tile["yield_units"] = 0
                    successes[index] = (position, name, units)
        elif name == "FERTILIZE":
            if (
                isinstance(tile, dict)
                and tile.get("kind") == "PLANT"
                and inventory.get("FERTILIZER", 0) > 0
            ):
                inventory["FERTILIZER"] -= 1
                tile["fertilized_until_day"] = max(
                    tile.get("fertilized_until_day", -1), day + 2
                )
                successes[index] = (position, name, units)
        elif name == "FEED":
            if (
                isinstance(tile, dict)
                and "animal" in tile
                and not tile.get("fed_today", False)
                and inventory.get("WHEAT", 0) > 0
            ):
                inventory["WHEAT"] -= 1
                tile["fed_today"] = True
                successes[index] = (position, name, units)
        elif name == "CARE":
            if (
                isinstance(tile, dict)
                and "animal" in tile
                and not tile.get("cared_today", False)
            ):
                tile["cared_today"] = True
                successes[index] = (position, name, units)
        elif name == "COLLECT_FERTILIZER":
            if (
                isinstance(tile, dict)
                and "animal" in tile
                and tile.get("fertilizer_available", False)
            ):
                tile["fertilizer_available"] = False
                inventory["FERTILIZER"] = inventory.get("FERTILIZER", 0) + 1
                successes[index] = (position, name, units)
        elif name == "DIG":
            if tile != "LOCKED" and tile is not None and not (
                isinstance(tile, dict) and "animal" in tile
            ):
                tiles[position] = None
                successes[index] = (position, name, units)
        elif name == "PICKUP" and position in shed_access and len(operation) >= 2:
            item = operation[1]
            amount = int(operation[2]) if len(operation) >= 3 else 1
            amount = min(max(0, amount), shed.get(item, 0))
            if amount > 0:
                shed[item] -= amount
                inventory[item] = inventory.get(item, 0) + amount
                successes[index] = (position, name, amount)
        elif name == "DROP" and position in shed_access:
            room = max(0, shed_capacity - sum(shed.values()))
            moved = 0
            for item, amount in list(inventory.items()):
                take = min(max(0, amount), room)
                if take > 0:
                    shed[item] = shed.get(item, 0) + take
                    moved += take
                    room -= take
                discarded[item] += max(0, amount - take)
                del inventory[item]
            successes[index] = (position, name, moved)
    return successes, tiles, inventories, shed, discarded


def _successful_position_operations(successes):
    result = collections.defaultdict(set)
    for position, name, _units in successes.values():
        result[position].add(name)
    return result


def _inventory_counter(inventories):
    total = collections.Counter()
    for inventory in inventories:
        for item, amount in inventory.items():
            if isinstance(amount, (int, float)):
                total[item] += amount
    return total


def _remaining_crop_units(crop, tile, next_day):
    held = tile.get("yield_units", 0)
    data = CROPS.get(crop, {})
    if not data.get("ongoing", False):
        return max(held, data.get("expected", held))
    first = int(tile.get("planted_day", 0)) + data["first"]
    productions = (
        first + index * data["interval"] for index in range(data["maximum"])
    )
    return held + sum(day >= next_day for day in productions)


def _counter_dict(counter):
    return {key: counter[key] for key in sorted(counter)}


class MetricsCollector:
    def __init__(self, cash_reserve=400, shed_capacity=100):
        self.cash_reserve = cash_reserve
        self.shed_capacity = shed_capacity
        self.counts = collections.Counter()
        self.by_crop = collections.Counter()
        self.by_animal = collections.Counter()
        self.by_operation = collections.Counter()
        self.by_market = collections.Counter()
        self.by_occupant_work = collections.Counter()
        self.by_work_route = collections.Counter()
        self.by_product = collections.Counter()
        self.daily = {}
        self._seen_days = set()
        self._previous_observation = None
        self._previous_action = None
        self._last_work = {}
        self._finished = False

    def wrap(self, agent):
        def observed(observation):
            snapshot = copy.deepcopy(observation)
            action = agent(observation)
            self.record(snapshot, copy.deepcopy(action))
            return action

        return observed

    def record(self, observation, action):
        if self._finished:
            raise RuntimeError("collector is finished")
        if self._previous_observation is not None:
            self._transition(
                self._previous_observation,
                self._previous_action,
                observation,
            )
        self._state(observation, action)
        self._actions(observation, action)
        self._previous_observation = copy.deepcopy(observation)
        self._previous_action = copy.deepcopy(action)

    def finish(self, observation, score, opponent_score, status="DONE"):
        if self._finished:
            raise RuntimeError("collector is finished")
        if self._previous_observation is not None:
            previous_step = self._previous_observation.get("step")
            final_step = observation.get("step")
            if final_step != previous_step:
                self._transition(
                    self._previous_observation,
                    self._previous_action,
                    observation,
                )
        self._terminal(observation)
        self.counts["score"] = score
        self.counts["opponent_score"] = opponent_score
        self.counts["score_delta"] = score - opponent_score
        self.counts["failures"] = int(status != "DONE")
        self._finished = True
        return self.report()

    def _state(self, observation, action):
        player = observation["player"]
        farm = observation["farms"][player]
        day = int(observation["day"])
        money = float(farm["money"])
        self.counts["calls"] += 1
        self.counts["cash_sum"] += money
        self.counts["cash_above_reserve_turns"] += money > self.cash_reserve
        self.counts["cash_excess_sum"] += max(0, money - self.cash_reserve)
        if day <= 18:
            self.counts["growth_cash_calls"] += 1
            self.counts["growth_cash_sum"] += money
            self.counts["growth_cash_above_reserve"] += money > self.cash_reserve
        urgent_water = 0
        urgent_feed = 0
        for _position, tile in _tile_items(farm):
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "PLANT":
                urgent_water += (
                    not tile.get("watered_today", False)
                    and tile.get("consecutive_unwatered", 0) >= 1
                )
            if "animal" in tile:
                urgent_feed += (
                    not tile.get("fed_today", False)
                    and tile.get("consecutive_unfed", 0) >= 1
                )
        self.counts["urgent_water_backlog_turns"] += urgent_water
        self.counts["urgent_feed_backlog_turns"] += urgent_feed
        self.counts["max_urgent_water_backlog"] = max(
            self.counts["max_urgent_water_backlog"], urgent_water
        )
        self.counts["max_urgent_feed_backlog"] = max(
            self.counts["max_urgent_feed_backlog"], urgent_feed
        )
        if day not in self._seen_days:
            self._seen_days.add(day)
            owned = list(_tile_items(farm))
            occupants = collections.Counter(_occupant(tile) for _position, tile in owned)
            crops = collections.Counter(
                tile["crop"] for _position, tile in owned
                if isinstance(tile, dict) and tile.get("kind") == "PLANT"
            )
            animal_counts = collections.Counter(
                tile["animal"] for _position, tile in owned
                if isinstance(tile, dict) and "animal" in tile
            )
            plants = sum(crops.values())
            animals = sum(animal_counts.values())
            productive = plants + animals
            self.counts["owned_tile_days"] += len(owned)
            self.counts["productive_tile_days"] += productive
            self.counts["empty_tile_days"] += occupants["EMPTY"]
            self.counts["weed_tile_days"] += occupants["WEED"]
            self.counts["plant_tile_days"] += plants
            self.counts["animal_tile_days"] += animals
            row = {
                "day": day,
                "money_open": money,
                "money_min": money,
                "money_max": money,
                "money_close": money,
                "owned_tiles": len(owned),
                "productive_tiles": productive,
                "empty_tiles": occupants["EMPTY"],
                "weed_tiles": occupants["WEED"],
                "hands_open": len(farm.get("hands", [])),
                "hands_max": len(farm.get("hands", [])),
                "urgent_water_max": urgent_water,
                "urgent_feed_max": urgent_feed,
                "unit_turns": 0,
                "movement": 0,
                "work": 0,
                "idle": 0,
                "overhead": 0,
                "missed_water": 0,
                "missed_feed": 0,
                "missed_care": 0,
                "crop_to_weed": 0,
                "lost_held_yield_units": 0,
                "escaped_animals": 0,
                "lost_pending_care_units": 0,
                "lost_animal_base_to_cap_units": 0,
                "discarded_units": 0,
                "operations": {},
                "crops": _counter_dict(crops),
                "animals": _counter_dict(animal_counts),
            }
            self.daily[day] = row
        row = self.daily[day]
        row["money_min"] = min(row["money_min"], money)
        row["money_max"] = max(row["money_max"], money)
        row["money_close"] = money
        row["hands_max"] = max(row["hands_max"], len(farm.get("hands", [])))
        row["urgent_water_max"] = max(row["urgent_water_max"], urgent_water)
        row["urgent_feed_max"] = max(row["urgent_feed_max"], urgent_feed)
        if int(observation["hour"]) == 23:
            self._end_of_day(observation, farm, action)

    def _end_of_day(self, observation, farm, action):
        successes, post_action_tiles, inventories, shed, drop_discarded = _action_effects(
            observation, action, self.shed_capacity
        )
        operation_map = _successful_position_operations(successes)
        self.counts["days"] += 1
        for position, _tile in _tile_items(farm):
            tile = post_action_tiles.get(position)
            if not isinstance(tile, dict):
                continue
            operations = operation_map[position]
            if tile.get("kind") == "PLANT":
                self.counts["plant_days"] += 1
                missed = not tile.get("watered_today", False) and "WATER" not in operations
                self.counts["missed_water_days"] += missed
                self.daily[int(observation["day"])]["missed_water"] += missed
            if "animal" in tile:
                self.counts["animal_days"] += 1
                missed_feed = not tile.get("fed_today", False) and "FEED" not in operations
                missed_care = not tile.get("cared_today", False) and "CARE" not in operations
                self.counts["missed_feed_days"] += missed_feed
                self.counts["missed_care_days"] += missed_care
                self.daily[int(observation["day"])]["missed_feed"] += missed_feed
                self.daily[int(observation["day"])]["missed_care"] += missed_care
                self.counts["fertilizer_available_animal_days"] += tile.get(
                    "fertilizer_available", False
                )
        carried = _inventory_counter(inventories)
        for item, amount in carried.items():
            self.by_product[f"eod_carried:{item}"] += amount
        self.counts["eod_carried_units"] += sum(carried.values())
        self.counts["eod_shed_units"] += sum(shed.values())
        self.counts["shed_overflow_exposure"] += max(
            0, sum(shed.values()) + sum(carried.values()) - self.shed_capacity
        )
        after_sales = dict(shed)
        for order in action.get("market", [])[:10]:
            if not order or order[0] != "SELL" or len(order) < 3:
                continue
            item = order[1]
            sold = min(max(0, int(order[2])), after_sales.get(item, 0))
            after_sales[item] = after_sales.get(item, 0) - sold
        room = max(0, self.shed_capacity - sum(after_sales.values()))
        discarded = sum(drop_discarded.values())
        for item, amount in drop_discarded.items():
            self.by_product[f"eod_discarded:{item}"] += amount
        for inventory in inventories:
            for item, amount in inventory.items():
                take = min(max(0, amount), room)
                room -= take
                lost = max(0, amount - take)
                discarded += lost
                self.by_product[f"eod_discarded:{item}"] += lost
        self.counts["shed_discarded_units"] += discarded
        self.daily[int(observation["day"])]["discarded_units"] += discarded

    def _actions(self, observation, action):
        farm = observation["farms"][observation["player"]]
        tiles = farm["tiles"]
        day = int(observation["day"])
        successes, _post_action_tiles, _inventories, _shed, _discarded = _action_effects(
            observation, action, self.shed_capacity
        )
        for unit_index, position, operation in _unit_operations(observation, action):
            name = operation[0]
            self.counts["unit_turns"] += 1
            self.by_operation[name] += 1
            row = self.daily[day]
            row["unit_turns"] += 1
            row["operations"][name] = row["operations"].get(name, 0) + 1
            x, y = position
            occupant = _occupant(tiles[y][x])
            if name in MOVES:
                self.counts["movement"] += 1
                row["movement"] += 1
            elif name == "PASS":
                self.counts["idle"] += 1
                row["idle"] += 1
            elif name in OVERHEAD:
                self.counts["overhead"] += 1
                row["overhead"] += 1
            else:
                self.counts["work"] += 1
                row["work"] += 1
                self.by_occupant_work[occupant] += 1
                key = day, unit_index
                if key in self._last_work:
                    previous = self._last_work[key]
                    distance = abs(position[0] - previous[0]) + abs(position[1] - previous[1])
                    self.counts["work_gaps"] += 1
                    self.counts["work_gap_distance"] += distance
                    self.counts["same_tile_work_gaps"] += distance == 0
                    self.by_work_route[f"gaps:{name}"] += 1
                    self.by_work_route[f"distance:{name}"] += distance
                    self.by_work_route[f"same_tile:{name}"] += distance == 0
                self._last_work[key] = position
            if name == "FERTILIZE" and unit_index in successes:
                self.counts["fertilizer_actions"] += 1
            if name == "COLLECT_FERTILIZER" and unit_index in successes:
                self.counts["fertilizer_collect_actions"] += 1
            if name == "PICKUP" and len(operation) >= 2:
                item = operation[1]
                self.by_product[f"pickup_requested_calls:{item}"] += 1
                if unit_index in successes:
                    units = successes[unit_index][2]
                    self.by_product[f"pickup_success_calls:{item}"] += 1
                    self.by_product[f"pickup_units:{item}"] += units
        for order in list(action.get("market", []))[:MAX_ORDERS]:
            if not order:
                continue
            name = order[0]
            self.by_market[name] += 1
            if len(order) < 3:
                continue
            item = order[1]
            amount = order[2]
            if not isinstance(amount, (int, float)):
                continue
            if name == "SELL":
                self.by_product[f"requested_sold:{item}"] += amount
                price = observation["market"].get("prices", {}).get(item, 0)
                self.by_product[f"quoted_revenue:{item}"] += amount * price
            if name.startswith("BUY"):
                self.by_product[f"requested_bought:{item}"] += amount

    def _transition(self, previous, previous_action, current):
        player = previous["player"]
        before_farm = previous["farms"][player]
        after_farm = current["farms"][player]
        previous_row = self.daily.get(int(previous["day"]))
        if previous_row is not None:
            money = float(after_farm["money"])
            previous_row["money_min"] = min(previous_row["money_min"], money)
            previous_row["money_max"] = max(previous_row["money_max"], money)
            previous_row["money_close"] = money
        successes, post_action_tiles, _inventories, _shed, _discarded = _action_effects(
            previous, previous_action, self.shed_capacity
        )
        operation_map = _successful_position_operations(successes)
        current_tiles = dict(_tile_items(after_farm))
        for position, before in _tile_items(before_farm):
            after = current_tiles.get(position)
            operations = operation_map[position]
            post_action = post_action_tiles.get(position)
            if (
                isinstance(post_action, dict)
                and post_action.get("kind") == "PLANT"
                and isinstance(after, dict)
                and after.get("kind") == "WEED"
            ):
                crop = post_action.get("crop", "PLANT")
                held = post_action.get("yield_units", 0)
                expected = _remaining_crop_units(
                    crop, post_action, int(current["day"])
                )
                drought = (
                    int(current["day"]) > int(previous["day"])
                    and not post_action.get("watered_today", False)
                    and post_action.get("consecutive_unwatered", 0) >= 1
                )
                self.counts["crop_to_weed"] += 1
                self.counts["lost_held_yield_units"] += held
                self.by_crop[f"crop_to_weed:{crop}"] += 1
                previous_row = self.daily.get(int(previous["day"]))
                if previous_row is not None:
                    previous_row["crop_to_weed"] += 1
                    previous_row["lost_held_yield_units"] += held
                if drought:
                    self.counts["drought_deaths"] += 1
                    self.counts["drought_expected_yield_units"] += max(held, expected)
                    self.counts["lost_seed_cost"] += CROPS.get(crop, {}).get("seed", 0)
                    self.by_crop[f"drought:{crop}"] += 1
                else:
                    self.counts["decayed_to_weed"] += 1
                    self.by_crop[f"decayed:{crop}"] += 1
                    if held > 0:
                        self.counts["decayed_with_yield"] += 1
                    else:
                        self.counts["exhausted_to_weed"] += 1
            if isinstance(before, dict) and before.get("kind") == "PLANT":
                crop = before.get("crop", "PLANT")
                units = sum(
                    units for success_position, name, units in successes.values()
                    if success_position == position and name == "HARVEST"
                )
                if units > 0:
                    self.counts["harvest_actions_with_yield"] += 1
                    self.counts["harvested_units"] += units
                    self.by_crop[f"harvested_tiles:{crop}"] += 1
                    self.by_crop[f"harvested_units:{crop}"] += units
                generated = sum(
                    units for success_position, name, units in successes.values()
                    if success_position == position and name == "WATER"
                )
                if _same_plant(before, after) and _same_plant(before, post_action):
                    increase = after.get("yield_units", 0) - post_action.get(
                        "yield_units", 0
                    )
                    if increase > 0:
                        generated += increase
                if generated > 0:
                    self.by_crop[f"yield_generated:{crop}"] += generated
            if isinstance(before, dict) and "animal" in before:
                animal = before["animal"]
                if _same_animal(before, post_action) and not _same_animal(before, after):
                    self.counts["escaped_animals"] += 1
                    held = post_action.get("yield_units", 0)
                    pending = post_action.get("pending_care_bonus", 0)
                    self.counts["escaped_held_yield_units"] += held
                    self.counts["lost_pending_care_units"] += pending
                    self.by_animal[f"escaped:{animal}"] += 1
                    self.by_animal[f"lost_pending_care:{animal}"] += pending
                    previous_row = self.daily.get(int(previous["day"]))
                    if previous_row is not None:
                        previous_row["escaped_animals"] += 1
                        previous_row["lost_pending_care_units"] += pending
                    if held > 0:
                        self.counts["escaped_with_yield"] += 1
                    data = ANIMALS.get(animal)
                    if data is not None:
                        first = before.get("placed_day", 0) + data["first"]
                        future = sum(
                            production > int(previous["day"])
                            for production in range(first, 30, data["interval"])
                        )
                        if future > 0:
                            self.counts["premature_escapes"] += 1
                            self.counts["escaped_future_productions"] += future
                if _same_animal(before, after):
                    pending_before = post_action.get("pending_care_bonus", 0)
                    pending_after = after.get("pending_care_bonus", 0)
                    fed = before.get("fed_today", False) or "FEED" in operations
                    if (
                        int(current["day"]) > int(previous["day"])
                        and pending_after < pending_before
                        and not fed
                    ):
                        lost = pending_before - pending_after
                        self.counts["lost_pending_care_units"] += lost
                        self.by_animal[f"lost_pending_care:{animal}"] += lost
                        previous_row = self.daily.get(int(previous["day"]))
                        if previous_row is not None:
                            previous_row["lost_pending_care_units"] += lost
                    data = ANIMALS.get(animal)
                    next_day = int(current["day"])
                    first = int(before.get("placed_day", 0)) + data["first"]
                    production = (
                        int(current["day"]) > int(previous["day"])
                        and next_day >= first
                        and (next_day - first) % data["interval"] == 0
                    )
                    if production:
                        room = max(
                            0, data["maximum"] - post_action.get("yield_units", 0)
                        )
                        realized_base = min(1, room)
                        realized_care = 0
                        if post_action.get("fed_today", False):
                            realized_care = min(
                                pending_before, max(0, room - realized_base)
                            )
                        lost_base = 1 - realized_base
                        lost_care = 0
                        if post_action.get("fed_today", False):
                            lost_care = pending_before - realized_care
                        self.counts["lost_animal_base_to_cap_units"] += lost_base
                        self.counts["lost_care_to_cap_units"] += lost_care
                        self.counts["lost_pending_care_units"] += lost_care
                        previous_row = self.daily.get(int(previous["day"]))
                        if previous_row is not None:
                            previous_row["lost_animal_base_to_cap_units"] += lost_base
                            previous_row["lost_pending_care_units"] += lost_care
                units = sum(
                    units for success_position, name, units in successes.values()
                    if success_position == position and name == "HARVEST"
                )
                if units > 0:
                    product = ANIMAL_PRODUCTS.get(animal, animal)
                    self.by_animal[f"harvested_units:{animal}"] += units
                    self.by_product[f"animal_harvested:{product}"] += units
            if isinstance(post_action, dict) and post_action.get("kind") == "PLANT":
                if not _same_plant(before, post_action):
                    crop = post_action.get("crop", "PLANT")
                    self.counts["planted_tiles"] += 1
                    self.counts["planted_seed_cost"] += CROPS.get(crop, {}).get("seed", 0)
                    self.by_crop[f"planted:{crop}"] += 1
            if isinstance(after, dict) and "animal" in after:
                if not _same_animal(before, after):
                    animal = after["animal"]
                    self.counts["placed_animals"] += 1
                    self.by_animal[f"placed:{animal}"] += 1
        before_units = [before_farm["farmer"], *before_farm.get("hands", [])]
        after_units = [after_farm["farmer"], *after_farm.get("hands", [])]
        if int(current["day"]) == int(previous["day"]):
            operations = _unit_operations(previous, previous_action)
            for (index, _position, operation), before_position, after_position in zip(
                operations, before_units, after_units
            ):
                if operation[0] not in MOVES:
                    continue
                if tuple(before_position) != tuple(after_position):
                    self.counts["successful_moves"] += 1
                else:
                    self.counts["invalid_moves"] += 1

    def _terminal(self, observation):
        farm = observation["farms"][observation["player"]]
        for _position, tile in _tile_items(farm):
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "PLANT":
                crop = tile.get("crop", "PLANT")
                units = tile.get("yield_units", 0)
                self.counts["terminal_plants"] += 1
                self.counts["terminal_standing_crop_units"] += units
                self.by_crop[f"terminal_tiles:{crop}"] += 1
                self.by_crop[f"terminal_units:{crop}"] += units
            if "animal" in tile:
                animal = tile["animal"]
                units = tile.get("yield_units", 0)
                self.counts["terminal_animals"] += 1
                self.counts["terminal_standing_animal_units"] += units
                self.by_animal[f"terminal:{animal}"] += 1
        carried = _inventory_totals(observation)
        shed = _private_totals(observation, "shed")
        for item in PRODUCTS:
            if carried[item]:
                self.by_product[f"terminal_carried:{item}"] += carried[item]
            if shed[item]:
                self.by_product[f"terminal_shed:{item}"] += shed[item]
        self.counts["terminal_carried_units"] = sum(
            amount for item, amount in carried.items() if item in PRODUCTS
        )
        self.counts["terminal_shed_product_units"] = sum(
            amount for item, amount in shed.items() if item in PRODUCTS
        )

    def report(self):
        calls = max(1, self.counts["calls"])
        growth_calls = max(1, self.counts["growth_cash_calls"])
        turns = max(1, self.counts["unit_turns"])
        owned_tile_days = max(1, self.counts["owned_tile_days"])
        plant_days = max(1, self.counts["plant_days"])
        animal_days = max(1, self.counts["animal_days"])
        work_gaps = max(1, self.counts["work_gaps"])
        productive_days = self.counts["productive_tile_days"]
        return {
            "schema": 1,
            "outcome": {
                "score": self.counts["score"],
                "opponent_score": self.counts["opponent_score"],
                "score_delta": self.counts["score_delta"],
                "failures": self.counts["failures"],
            },
            "capital": {
                "mean_cash": self.counts["cash_sum"] / calls,
                "cash_above_reserve_rate": self.counts["cash_above_reserve_turns"] / calls,
                "mean_cash_excess": self.counts["cash_excess_sum"] / calls,
                "mean_cash_through_day_18": self.counts["growth_cash_sum"] / growth_calls,
                "cash_above_reserve_rate_through_day_18": (
                    self.counts["growth_cash_above_reserve"] / growth_calls
                ),
                "planted_seed_cost": self.counts["planted_seed_cost"],
                "lost_seed_cost": self.counts["lost_seed_cost"],
            },
            "field": {
                "owned_tile_days": self.counts["owned_tile_days"],
                "productive_tile_days": self.counts["productive_tile_days"],
                "productive_occupancy": self.counts["productive_tile_days"] / owned_tile_days,
                "empty_tile_days": self.counts["empty_tile_days"],
                "weed_tile_days": self.counts["weed_tile_days"],
                "plant_tile_days": self.counts["plant_tile_days"],
                "animal_tile_days": self.counts["animal_tile_days"],
            },
            "crops": {
                "planted_tiles": self.counts["planted_tiles"],
                "harvest_actions_with_yield": self.counts["harvest_actions_with_yield"],
                "harvested_units": self.counts["harvested_units"],
                "crop_to_weed": self.counts["crop_to_weed"],
                "drought_deaths": self.counts["drought_deaths"],
                "decayed_to_weed": self.counts["decayed_to_weed"],
                "decayed_with_yield": self.counts["decayed_with_yield"],
                "exhausted_to_weed": self.counts["exhausted_to_weed"],
                "lost_held_yield_units": self.counts["lost_held_yield_units"],
                "drought_expected_yield_units": self.counts[
                    "drought_expected_yield_units"
                ],
                "missed_water_rate": self.counts["missed_water_days"] / plant_days,
                "terminal_plants": self.counts["terminal_plants"],
                "terminal_standing_units": self.counts["terminal_standing_crop_units"],
                "by_crop": _counter_dict(self.by_crop),
            },
            "animals": {
                "placed": self.counts["placed_animals"],
                "escaped": self.counts["escaped_animals"],
                "escaped_held_yield_units": self.counts["escaped_held_yield_units"],
                "escaped_with_yield": self.counts["escaped_with_yield"],
                "premature_escapes": self.counts["premature_escapes"],
                "escaped_future_productions": self.counts["escaped_future_productions"],
                "lost_pending_care_units": self.counts["lost_pending_care_units"],
                "lost_care_to_cap_units": self.counts["lost_care_to_cap_units"],
                "lost_base_to_cap_units": self.counts[
                    "lost_animal_base_to_cap_units"
                ],
                "missed_feed_rate": self.counts["missed_feed_days"] / animal_days,
                "missed_care_rate": self.counts["missed_care_days"] / animal_days,
                "terminal_animals": self.counts["terminal_animals"],
                "terminal_standing_units": self.counts["terminal_standing_animal_units"],
                "by_animal": _counter_dict(self.by_animal),
            },
            "fertilizer": {
                "used": self.counts["fertilizer_actions"],
                "collected": self.counts["fertilizer_collect_actions"],
                "available_animal_days": self.counts["fertilizer_available_animal_days"],
            },
            "labour": {
                "unit_turns": self.counts["unit_turns"],
                "movement_rate": self.counts["movement"] / turns,
                "successful_move_rate": self.counts["successful_moves"] / max(
                    1, self.counts["movement"]
                ),
                "invalid_moves": self.counts["invalid_moves"],
                "work_rate": self.counts["work"] / turns,
                "idle_rate": self.counts["idle"] / turns,
                "overhead_rate": self.counts["overhead"] / turns,
                "mean_work_gap": self.counts["work_gap_distance"] / work_gaps,
                "same_tile_work_rate": self.counts["same_tile_work_gaps"] / work_gaps,
                "urgent_water_backlog_per_call": (
                    self.counts["urgent_water_backlog_turns"] / calls
                ),
                "urgent_feed_backlog_per_call": (
                    self.counts["urgent_feed_backlog_turns"] / calls
                ),
                "max_urgent_water_backlog": self.counts["max_urgent_water_backlog"],
                "max_urgent_feed_backlog": self.counts["max_urgent_feed_backlog"],
                "by_operation": _counter_dict(self.by_operation),
                "work_by_occupant": _counter_dict(self.by_occupant_work),
                "work_route_by_operation": _counter_dict(self.by_work_route),
            },
            "logistics": {
                "eod_carried_units": self.counts["eod_carried_units"],
                "eod_shed_units": self.counts["eod_shed_units"],
                "mean_eod_carried_units": self.counts["eod_carried_units"] / max(
                    1, self.counts["days"]
                ),
                "mean_eod_shed_units": self.counts["eod_shed_units"] / max(
                    1, self.counts["days"]
                ),
                "shed_overflow_exposure": self.counts["shed_overflow_exposure"],
                "shed_discarded_units": self.counts["shed_discarded_units"],
                "terminal_carried_units": self.counts["terminal_carried_units"],
                "terminal_shed_product_units": self.counts["terminal_shed_product_units"],
            },
            "market": {
                "by_order": _counter_dict(self.by_market),
                "by_product": _counter_dict(self.by_product),
            },
            "efficiency": {
                "score_per_productive_tile_day": (
                    self.counts["score"] / productive_days if productive_days else 0.0
                ),
                "harvested_units_per_plant_tile_day": (
                    self.counts["harvested_units"] / max(1, self.counts["plant_tile_days"])
                ),
                "score_per_work_action": (
                    self.counts["score"] / self.counts["work"]
                    if self.counts["work"] else 0.0
                ),
            },
            "daily": [self.daily[day] for day in sorted(self.daily)],
        }


def _flatten_numbers(value, prefix=""):
    result = {}
    if isinstance(value, dict):
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else key
            result.update(_flatten_numbers(child, child_prefix))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        result[prefix] = float(value)
    return result


def _aggregate_numeric_rows(rows, group_ids=None):
    flattened = [_flatten_numbers(row) for row in rows]
    keys = sorted(set().union(*(row.keys() for row in flattened))) if flattened else []
    if group_ids is None:
        group_ids = list(range(len(rows)))
    if len(group_ids) != len(rows):
        raise ValueError("group_ids must match rows")
    metrics = {}
    for key in keys:
        values = [row.get(key, 0.0) for row in flattened]
        grouped = collections.defaultdict(list)
        for group_id, value in zip(group_ids, values):
            grouped[group_id].append(value)
        group_values = [statistics.mean(values) for values in grouped.values()]
        margin = 0.0
        if len(group_values) > 1:
            margin = 1.96 * statistics.stdev(group_values) / math.sqrt(len(group_values))
        metrics[key] = {
            "mean": statistics.mean(values),
            "margin95": margin,
            "min": min(values),
            "max": max(values),
        }
    return metrics


def aggregate_reports(reports, group_ids=None):
    if group_ids is None:
        group_ids = list(range(len(reports)))
    if len(group_ids) != len(reports):
        raise ValueError("group_ids must match reports")
    metrics = _aggregate_numeric_rows(reports, group_ids)
    days = sorted({row["day"] for report in reports for row in report.get("daily", [])})
    daily = []
    for day in days:
        rows = []
        daily_groups = []
        for report, group_id in zip(reports, group_ids):
            for row in report.get("daily", []):
                if row["day"] == day:
                    rows.append(row)
                    daily_groups.append(group_id)
        daily.append({
            "day": day,
            "metrics": _aggregate_numeric_rows(rows, daily_groups),
        })
    return {"reports": len(reports), "metrics": metrics, "daily": daily}
