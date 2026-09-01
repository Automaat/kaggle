import os


class EconomicTaskScheduler:
    def __init__(self):
        self.reset()

    def reset(self):
        self.assignments = {}
        self.values = {}
        self.positions = ()
        self.distance_price = float(os.environ.get("AGENT2_ECONOMIC_DISTANCE_PRICE", "100"))
        self.distance_prices = {}
        self.fast_opponent = False
        self.market_profile = None
        self.targets = {}
        self.day = None

    def capture(self, module, observation, tasks, units, inventories, route_owners=None):
        day = int(observation["day"])
        if day != self.day:
            self.targets = {}
            self.day = day
        self.positions = tuple(tuple(position) for position in units)
        self.distance_price = float(os.environ.get("AGENT2_ECONOMIC_DISTANCE_PRICE", "100"))
        threshold = float(os.environ.get("AGENT2_ECONOMIC_URGENT_RATIO", "-1"))
        urgent_ratio = sum(task[0] == 0 for task in tasks) / max(1, len(units))
        if threshold >= 0 and urgent_ratio >= threshold:
            self.distance_price = float(os.environ.get(
                "AGENT2_ECONOMIC_URGENT_DISTANCE_PRICE", "70"
            ))
        player = int(observation["player"])
        opponent = observation["farms"][1 - player]
        if self.market_profile is None and day >= 1:
            cash_threshold = float(os.environ.get(
                "AGENT2_PROFILE_OPPONENT_CASH", "48"
            ))
            self.market_profile = (
                "urgent" if float(opponent["money"]) <= cash_threshold else "route"
            )
        opponent_assets = sum(
            isinstance(tile, dict)
            and (tile.get("kind") == "PLANT" or tile.get("animal") in module.ANIMALS)
            for row in opponent["tiles"]
            for tile in row
        )
        asset_threshold = int(os.environ.get("AGENT2_ECONOMIC_FAST_OPPONENT_TILES", "30"))
        detection_day = int(os.environ.get("AGENT2_ECONOMIC_FAST_OPPONENT_DAY", "9"))
        if asset_threshold > 0 and int(observation["day"]) <= detection_day:
            self.fast_opponent = self.fast_opponent or opponent_assets >= asset_threshold
        if self.fast_opponent:
            self.distance_price = float(os.environ.get(
                "AGENT2_ECONOMIC_FAST_OPPONENT_DISTANCE_PRICE", "70"
            ))
        self.values = {
            index: self._task_value(module, observation, task)
            for index, task in enumerate(tasks)
        }
        if self.market_profile == "urgent":
            urgent_water = float(os.environ.get(
                "AGENT2_PROFILE_URGENT_WATER", "1100"
            ))
            for index, task in enumerate(tasks):
                if task[3][0] == "WATER!":
                    self.values[index] += urgent_water - 1300.0
        self.distance_prices = {
            index: self._task_distance_price(task)
            for index, task in enumerate(tasks)
        }
        pairs = []
        base_route_bonus = float(os.environ.get("AGENT2_ECONOMIC_ROUTE_BONUS", "100"))
        water_route_bonus = float(os.environ.get(
            "AGENT2_ECONOMIC_WATER_ROUTE_BONUS", "600"
        ))
        deficit = int(os.environ.get("AGENT2_ECONOMIC_WATER_ROUTE_DEFICIT", "500"))
        start_day = int(os.environ.get("AGENT2_ECONOMIC_WATER_ROUTE_START_DAY", "9"))
        own_money = observation["farms"][player]["money"]
        opponent_money = opponent["money"]
        if (
            self.market_profile != "route"
            or deficit >= 0 and (day < start_day or own_money + deficit > opponent_money)
        ):
            water_route_bonus = base_route_bonus
        for task_index, task in enumerate(tasks):
            _priority, x, y, operation_data = task
            operation, item = operation_data
            for unit_index, position in enumerate(self.positions):
                inventory = inventories[unit_index] if unit_index < len(inventories) else {}
                if not module._can_do(operation, item, inventory):
                    continue
                distance = abs(position[0] - x) + abs(position[1] - y)
                distance_price = self.distance_prices[task_index]
                utility = self.values[task_index] - distance_price * distance
                if distance == 0:
                    utility += float(os.environ.get("AGENT2_ECONOMIC_UNDERFOOT", "1200"))
                if self.targets.get(unit_index) == (x, y):
                    utility += float(os.environ.get("AGENT2_ECONOMIC_STICKY", "0"))
                owner = (route_owners or {}).get((x, y))
                route_bonus = base_route_bonus
                if operation == "WATER":
                    route_bonus = water_route_bonus
                if owner == unit_index:
                    utility += route_bonus
                elif owner is not None:
                    utility -= route_bonus
                pairs.append((utility, -distance, -task_index, -unit_index))
        assignments = {}
        assigned_tasks = set()
        for _utility, _distance, negative_task, negative_unit in sorted(pairs, reverse=True):
            task_index = -negative_task
            unit_index = -negative_unit
            if unit_index in assignments or task_index in assigned_tasks:
                continue
            assignments[unit_index] = task_index
            assigned_tasks.add(task_index)
        self.assignments = assignments

    def choose(self, candidates, chosen, unit_index):
        if not candidates:
            return chosen
        assigned = self.assignments.get(int(unit_index))
        selected = next((candidate for candidate in candidates if candidate[0] == assigned), None)
        if selected is not None:
            self.targets[int(unit_index)] = (selected[2], selected[3])
            return selected[0]
        position = self.positions[int(unit_index)]
        best = max(candidates, key=lambda candidate: (
            self.values.get(candidate[0], 0.0)
            - self.distance_prices.get(candidate[0], self.distance_price) * candidate[5]
            + (float(os.environ.get("AGENT2_ECONOMIC_UNDERFOOT", "1200"))
               if position == (candidate[2], candidate[3]) else 0.0),
            -candidate[5],
            -candidate[0],
        ))
        self.targets[int(unit_index)] = (best[2], best[3])
        return best[0]

    def _task_distance_price(self, task):
        operation = task[3][0]
        if operation == "WATER":
            return float(os.environ.get(
                "AGENT2_ECONOMIC_SAFE_WATER_DISTANCE_PRICE", str(self.distance_price)
            ))
        return self.distance_price

    @staticmethod
    def _task_value(module, observation, task):
        priority, x, y, operation_data = task
        operation, item = operation_data
        day = int(observation["day"])
        hour = int(observation["hour"])
        player = int(observation["player"])
        tile = observation["farms"][player]["tiles"][y][x]
        prices = observation["market"]["prices"]
        base = {
            "FEED!": 1500.0,
            "WATER!": 1300.0,
            "HARVEST": 1050.0,
            "FEED": 950.0,
            "CARE": 900.0,
            "PLACE": 850.0,
            "BUILD": 800.0,
            "PLANT": 780.0,
            "WATER": 600.0,
            "FERTILIZE": 500.0,
            "COLLECT_FERTILIZER": 450.0,
            "DIG": 350.0,
        }.get(operation, 300.0)
        if priority == 0:
            base += max(0, hour - 10) * 90.0
        if operation == "PLANT" and item in module.CROPS:
            data = module.CROPS[item]
            units = module._effective_yield(item)
            base += max(0.0, prices.get(item, 0) * units - data["seed"]) / max(
                1, module.LIFESPAN[item]
            )
        if isinstance(tile, dict) and tile.get("kind") == "PLANT":
            crop = tile.get("crop")
            price = prices.get(crop, 0)
            yield_units = float(tile.get("yield_units", 0))
            if operation == "HARVEST":
                base += price * yield_units
            elif operation == "WATER!":
                remaining = max(1, module.LAST_DAY - day)
                base += price * max(1.0, yield_units) / remaining
            elif operation == "WATER" and tile.get("fertilized_until_day", -1) >= day:
                base += price
        if isinstance(tile, dict) and tile.get("animal") in module.ANIMALS:
            product = module.ANIMALS[tile["animal"]]["product"]
            price = prices.get(product, 0)
            pending = float(tile.get("pending_care_bonus", 0))
            if operation in {"FEED", "FEED!"}:
                base += price * (1.0 + pending)
            elif operation == "CARE":
                base += price
            elif operation == "HARVEST":
                base += price * float(tile.get("yield_units", 0))
        return base
