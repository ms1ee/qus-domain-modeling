"""Grid-based path planning for riders.

The city is an 800x800 unit map made of 100x100 unit blocks. Restaurants and
customers sit on street intersections (coordinates that are multiples of 100).
Routes always follow streets: a route is a sequence of axis-aligned legs, so a
rider only ever moves horizontally or vertically.

Conflict handling: riders never block one another, so they may share streets
and cells. Because no rider ever waits for another, deadlock cannot occur.
"""

import logging
from typing import List, Sequence, Tuple

logger = logging.getLogger("dispatch.path")

Point = Tuple[int, int]

GRID_CELL = 100
MAP_SIZE = 800


class PathPlanner:
    """Stateless helper that computes and advances street-following routes."""

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_street_point(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % GRID_CELL == 0 or y % GRID_CELL == 0

    @staticmethod
    def is_straight_approach(start: Point, goal: Point) -> bool:
        """Return True when the goal is directly above/below/left/right of start.

        This is the "special location" case: the rider travels along a single
        street without a corner.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    @staticmethod
    def build_route(start: Point, goal: Point) -> List[Point]:
        """Build a street-following route from ``start`` to ``goal``.

        Straight lines are used when start and goal share an x or y value.
        Otherwise a single right-angle corner is used. The horizontal leg is
        preferred when the start row lies on a street.

        Args:
            start: Current (x, y) position.
            goal: Destination (x, y) position.

        Returns:
            List of waypoints ending with ``goal``. Empty waypoints are kept
            so the caller can detect arrival.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [(gx, gy)]
        if sy % GRID_CELL == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        return [corner, (gx, gy)]

    @classmethod
    def plan_route(cls, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Build one continuous route visiting ``stops`` in order.

        Args:
            start: Starting (x, y) position.
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Concatenated list of waypoints.
        """
        route: List[Point] = []
        current = start
        for stop in stops:
            route.extend(cls.build_route(current, stop))
            current = stop
        return route

    @classmethod
    def route_length(cls, start: Point, route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route starting at ``start``."""
        total = 0
        current = start
        for point in route:
            total += cls.manhattan(current, point)
            current = point
        return total

    @classmethod
    def estimate_ticks(cls, start: Point, stops: Sequence[Point], speed: int) -> int:
        """Estimate the number of ticks needed to visit all stops in sequence.

        The estimate mirrors Rider.move(): arriving at a stop consumes the
        current tick and the next leg starts on the following tick.

        Args:
            start: Starting position.
            stops: Ordered destinations.
            speed: Units per tick.

        Returns:
            Estimated number of ticks.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        total = 0
        current = start
        for stop in stops:
            route = cls.build_route(current, stop)
            x, y = current
            while route:
                x, y, route, _ = cls.advance(x, y, route, speed)
                total += 1
            current = stop
        return total

    @staticmethod
    def advance(x: int, y: int, route: Sequence[Point], speed: int):
        """Move a position along a route by up to ``speed`` units.

        Waypoints already reached are removed. Leftover budget carries over to
        the next leg in the same tick, so turning a corner costs no extra time.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            route: Remaining waypoints.
            speed: Maximum distance to move this tick.

        Returns:
            Tuple (new_x, new_y, remaining_route, distance_moved).
        """
        remaining = list(route)
        budget = int(speed)
        moved = 0
        while remaining:
            tx, ty = remaining[0]
            if x == tx and y == ty:
                remaining.pop(0)
                continue
            if budget <= 0:
                break
            if x != tx:
                step = min(abs(tx - x), budget)
                x += step if tx > x else -step
            else:
                step = min(abs(ty - y), budget)
                y += step if ty > y else -step
            budget -= step
            moved += step
        return x, y, remaining, moved
