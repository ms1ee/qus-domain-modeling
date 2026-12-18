"""Grid-based path planning for the dispatch simulator.

Coordinates range over 0..800. Streets are the grid lines where the x or the
y coordinate is a multiple of 100. Restaurants and customers sit on street
intersections (both coordinates multiples of 100). Movement happens on a
lattice with spacing ``POINT_STEP`` (50 units), and a lattice segment is only
passable when it lies on a street. Dijkstra's algorithm with a turn penalty
produces shortest routes that prefer straight streets and few right-angle
turns.
"""

import heapq
import logging
import random

import config

logger = logging.getLogger(__name__)

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_NO_DIRECTION = -1
TAG_RESTAURANT = "restaurant"
TAG_CUSTOMER = "customer"
TAG_NONE = ""


class PathPlanner:
    """Plans street-constrained routes on the 800x800 map.

    The planner is stateless apart from configuration, so one instance can be
    shared by many riders.
    """

    @staticmethod
    def is_in_bounds(x, y):
        """Return True when ``(x, y)`` lies inside the map.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return (config.COORD_MIN <= x <= config.MAP_SIZE
                and config.COORD_MIN <= y <= config.MAP_SIZE)

    @staticmethod
    def is_node(x, y):
        """Return True when ``(x, y)`` is a street intersection / location.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % config.CELL_SIZE == 0 and y % config.CELL_SIZE == 0

    @staticmethod
    def is_road(x, y):
        """Return True when ``(x, y)`` lies on a street inside the map.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        if not PathPlanner.is_in_bounds(x, y):
            return False
        return x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0

    @staticmethod
    def snap_to_node(value):
        """Snap one coordinate to the nearest multiple of the cell size.

        Args:
            value: Raw coordinate in the range 0..800.

        Returns:
            int: Snapped coordinate clamped to the map bounds.
        """
        cell = config.CELL_SIZE
        snapped = ((int(value) + cell // 2) // cell) * cell
        return max(config.COORD_MIN, min(config.MAP_SIZE, snapped))

    @staticmethod
    def cell_of(x, y):
        """Return the grid cell index ``(grid_x, grid_y)`` containing a point.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        cell = config.CELL_SIZE
        last = config.GRID_SIZE - 1
        return (min(x // cell, last), min(y // cell, last))

    @staticmethod
    def cell_center(grid_x, grid_y):
        """Return the centre point of a grid cell.

        Uses ``center_x = (grid_x // 100) * 100 + 50`` from the PRD.

        Args:
            grid_x: X coordinate or cell-indexing value.
            grid_y: Y coordinate or cell-indexing value.
        """
        cell = config.CELL_SIZE
        half = cell // 2
        return ((grid_x // cell) * cell + half, (grid_y // cell) * cell + half)

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: Tuple ``(x, y)``.
            b: Tuple ``(x, y)``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def random_road_point(rng=random):
        """Pick a random lattice point lying on a street.

        Args:
            rng: Object providing ``choice``; defaults to the random module.

        Returns:
            tuple: ``(x, y)`` on a road.
        """
        step = config.POINT_STEP
        candidates = [
            (x, y)
            for x in range(0, config.MAP_SIZE + 1, step)
            for y in range(0, config.MAP_SIZE + 1, step)
            if PathPlanner.is_road(x, y)
        ]
        return rng.choice(candidates)

    @staticmethod
    def _segment_on_road(a, b):
        """Return True when the unit segment ``a``-``b`` lies on a street.

        Args:
            a: Tuple ``(x, y)``.
            b: Tuple ``(x, y)``, adjacent to ``a`` on the lattice.
        """
        if a[1] == b[1]:
            return a[1] % config.CELL_SIZE == 0
        return a[0] % config.CELL_SIZE == 0

    def find_path(self, start, goal):
        """Find the shortest street-constrained path between two road points.

        Args:
            start: Tuple ``(x, y)`` of the origin on a road.
            goal: Tuple ``(x, y)`` of the destination on a road.

        Returns:
            tuple: ``(path, distance)`` where ``path`` is the list of lattice
            points after ``start`` up to and including ``goal`` and
            ``distance`` is the total travelled length in units.

        Raises:
            ValueError: If either point is off-road or no path exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not self.is_road(*start) or not self.is_road(*goal):
            raise ValueError(f"path endpoints must be on a road: {start} -> {goal}")
        if start == goal:
            return [], 0.0

        step = config.POINT_STEP
        origin = (start, _NO_DIRECTION)
        best = {origin: 0.0}
        prev = {}
        settled = set()
        heap = [(0.0, start, _NO_DIRECTION)]
        found = None

        while heap:
            cost, point, direction = heapq.heappop(heap)
            key = (point, direction)
            if key in settled:
                continue
            settled.add(key)
            if point == goal:
                found = key
                break
            for new_dir, (dx, dy) in enumerate(_DIRECTIONS):
                nxt = (point[0] + dx * step, point[1] + dy * step)
                if not self.is_in_bounds(*nxt):
                    continue
                if not self._segment_on_road(point, nxt):
                    continue
                step_cost = step
                if direction != _NO_DIRECTION and new_dir != direction:
                    step_cost += config.TURN_PENALTY
                new_cost = cost + step_cost
                new_key = (nxt, new_dir)
                if new_cost < best.get(new_key, float("inf")):
                    best[new_key] = new_cost
                    prev[new_key] = key
                    heapq.heappush(heap, (new_cost, nxt, new_dir))

        if found is None:
            raise ValueError(f"no street path from {start} to {goal}")

        path = []
        key = found
        while key != origin:
            path.append(key[0])
            key = prev[key]
        path.reverse()

        distance = 0.0
        last = start
        for point in path:
            distance += self.manhattan(last, point)
            last = point
        return path, distance

    def plan_route(self, position, restaurant, customer):
        """Plan the continuous route position -> restaurant -> customer.

        Args:
            position: Rider's current road position ``(x, y)``.
            restaurant: Restaurant location ``(x, y)``.
            customer: Customer location ``(x, y)``.

        Returns:
            tuple: ``(waypoints, total_distance)``. Each waypoint is a tuple
            ``(x, y, tag)`` where tag is ``"restaurant"``, ``"customer"`` or
            an empty string for intermediate points.
        """
        waypoints = []
        total = 0.0
        legs = (
            (tuple(position), tuple(restaurant), TAG_RESTAURANT),
            (tuple(restaurant), tuple(customer), TAG_CUSTOMER),
        )
        for origin, destination, tag in legs:
            path, distance = self.find_path(origin, destination)
            total += distance
            if not path:
                path = [destination]
            for point in path[:-1]:
                waypoints.append((point[0], point[1], TAG_NONE))
            waypoints.append((destination[0], destination[1], tag))
        return waypoints, total
