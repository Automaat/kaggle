from collections import defaultdict
import math
import os


class DailyRouteScheduler:
    def __init__(self):
        self.reset()

    def reset(self):
        self.day = None
        self.unit_count = 0
        self.routes = {}
        self.owners = {}
        self.cursors = {}
        self.positions = ()
        self.player = 0
        self.board_size = 10

    def begin(self, obs):
        self.positions = ()
        self.player = int(obs["player"])
        self.board_size = len(obs["farms"][self.player]["tiles"])

    def capture(self, graph, _protected, units, _inventories):
        self.positions = tuple(tuple(position) for position in units)
        if graph.day != self.day or len(units) != self.unit_count:
            self._build_routes(graph, units)

    def choose(self, candidates, chosen, unit_index):
        selected = next((candidate for candidate in candidates if candidate[0] == chosen), None)
        if selected is None:
            return chosen
        unit = int(unit_index)
        position = self.positions[unit]
        safe_class = selected[-1]
        base_distance = selected[5]
        detour = int(os.environ.get("AGENT2_DAILY_ROUTE_DETOUR", "6"))
        route = self.routes.get(unit, ())
        cursor = self.cursors.get(unit, 0)
        ranked = []
        for candidate in candidates:
            if candidate[-1] != safe_class or candidate[5] > base_distance + detour:
                continue
            point = (candidate[2], candidate[3])
            operation = candidate[4][0]
            owner = self.owners.get(point)
            supplied = operation in {"FEED", "FEED!", "FERTILIZE", "PLACE"}
            if owner not in (None, unit) and position != point and not supplied:
                continue
            route_index = route.index(point) if point in route else len(route)
            ranked.append((
                (
                    0 if position == point else 1,
                    0 if route_index >= cursor else 1,
                    max(0, route_index - cursor),
                    candidate[5],
                    candidate[0],
                ),
                candidate,
                route_index,
            ))
        if not ranked:
            return chosen
        _key, candidate, route_index = min(ranked)
        if route_index < len(route):
            self.cursors[unit] = route_index
        return candidate[0]

    def _build_routes(self, graph, units):
        self.day = graph.day
        self.unit_count = len(units)
        self.cursors = {index: 0 for index in range(len(units))}
        weights = defaultdict(int)
        for node in graph.nodes:
            weights[(node.x, node.y)] += 3 if node.priority == 0 else 1
        center = (self.board_size - 1) / 2
        path = sorted(
            weights,
            key=lambda point: (
                math.atan2(point[1] - center, point[0] - center),
                abs(point[0] - center) + abs(point[1] - center),
                point,
            ),
        )
        routes = self._split(path, weights, len(units))
        routes = [self._nearest_path(route, weights) for route in routes]
        remaining_units = set(range(len(units)))
        assigned = {}
        for route in sorted(routes, key=lambda value: -sum(weights[point] for point in value)):
            if not remaining_units:
                break
            unit = min(
                remaining_units,
                key=lambda index: (
                    self._distance(tuple(units[index]), route[0]),
                    index,
                ),
            )
            assigned[unit] = route
            remaining_units.remove(unit)
        self.routes = {index: tuple(assigned.get(index, ())) for index in range(len(units))}
        self.owners = {
            point: unit
            for unit, route in self.routes.items()
            for point in route
        }

    def _nearest_path(self, points, weights):
        remaining = set(points)
        path = []
        position = min(
            remaining,
            key=lambda point: (
                self._distance(self._nearest_shed_port(point), point),
                -weights[point],
                point,
            ),
        )
        while remaining:
            target = min(
                remaining,
                key=lambda point: (
                    self._distance(position, point),
                    -weights[point],
                    point,
                ),
            )
            path.append(target)
            remaining.remove(target)
            position = target
        return path

    @staticmethod
    def _split(path, weights, count):
        if count <= 0 or not path:
            return []
        target = max(1, sum(weights[point] for point in path) / count)
        routes = []
        route = []
        load = 0
        for point in path:
            if route and load >= target and len(routes) < count - 1:
                routes.append(route)
                route = []
                load = 0
            route.append(point)
            load += weights[point]
        if route:
            routes.append(route)
        return routes

    def _nearest_shed_port(self, point):
        high = self.board_size // 2
        low = high - 1
        ports = ((low, low), (high, low), (low, high), (high, high))
        return min(ports, key=lambda port: self._distance(point, port))

    @staticmethod
    def _distance(left, right):
        return abs(left[0] - right[0]) + abs(left[1] - right[1])
