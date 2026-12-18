"""Grid-based path planning for riders on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Grid lines (x or y is a multiple of
100) are streets. Points where both coordinates are multiples of 100 are
restaurant/customer locations (street intersections). Riders always move along
streets using axis-aligned segments with at most one right-angle turn.
"""

import math
import random

MAP_SIZE = 800
GRID_STEP = 100


class PathPlanner:
    """Stateless helpers for street-following routes."""

    @staticmethod
    def in_bounds(x, y):
        """Return True when the point lies inside the 0-800 map range."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def is_location(x, y):
        """Return True when the point is a restaurant/customer location."""
        return x % GRID_STEP == 0 and y % GRID_STEP == 0

    @staticmethod
    def is_on_road(x, y):
        """Return True when the point lies on a street (grid line)."""
        return x % GRID_STEP == 0 or y % GRID_STEP == 0

    @staticmethod
    def _segment_ok(ax, ay, bx, by):
        """Return True if the axis-aligned segment a->b lies on a street."""
        if ax == bx:
            return ax % GRID_STEP == 0
        if ay == by:
            return ay % GRID_STEP == 0
        return False

    @classmethod
    def plan(cls, sx, sy, gx, gy):
        """Plan a street route from (sx, sy) to (gx, gy).

        The route prefers a single right-angle turn. Waypoints are returned
        without the start point; the last waypoint is the goal.

        Args:
            sx, sy: Start coordinates (must be on a street).
            gx, gy: Goal coordinates (must be on a street).

        Returns:
            List of (x, y) waypoints. Empty when start equals goal.

        Raises:
            ValueError: If a point is out of bounds or off the street grid,
                or no street-following route exists.
        """
        for px, py in ((sx, sy), (gx, gy)):
            if not cls.in_bounds(px, py):
                raise ValueError(f"point ({px}, {py}) is out of bounds")
            if not cls.is_on_road(px, py):
                raise ValueError(f"point ({px}, {py}) is not on a street")
        start = (sx, sy)
        goal = (gx, gy)
        if start == goal:
            return []

        # Candidate corners: horizontal-first and vertical-first.
        candidates = [(gx, sy), (sx, gy)]
        for corner in candidates:
            if not (cls._segment_ok(sx, sy, corner[0], corner[1])
                    and cls._segment_ok(corner[0], corner[1], gx, gy)):
                continue
            route = []
            previous = start
            for point in (corner, goal):
                if point != previous:
                    route.append(point)
                    previous = point
            return route
        raise ValueError(f"no street route from {start} to {goal}")

    @classmethod
    def plan_full(cls, sx, sy, rx, ry, cx, cy):
        """Plan the continuous route start -> restaurant -> customer.

        Args:
            sx, sy: Current position.
            rx, ry: Restaurant location.
            cx, cy: Customer location.

        Returns:
            Combined list of waypoints.
        """
        route = cls.plan(sx, sy, rx, ry)
        route.extend(cls.plan(rx, ry, cx, cy))
        return route

    @staticmethod
    def walk(x, y, route, steps):
        """Advance a position along a route by at most ``steps`` units.

        The ``route`` list is mutated: waypoints that have been reached are
        removed from its front.

        Args:
            x, y: Current position.
            route: Mutable list of remaining waypoints.
            steps: Maximum Manhattan distance to travel this tick.

        Returns:
            Tuple (x, y) of the new position.
        """
        remaining = steps
        while remaining > 0 and route:
            tx, ty = route[0]
            if x == tx and y == ty:
                route.pop(0)
                continue
            if x != tx:
                delta = tx - x
                move = min(abs(delta), remaining)
                x += move if delta > 0 else -move
            else:
                delta = ty - y
                move = min(abs(delta), remaining)
                y += move if delta > 0 else -move
            remaining -= move
            if x == tx and y == ty:
                route.pop(0)
        return x, y

    @staticmethod
    def route_length(start, route):
        """Return the total Manhattan length of ``route`` starting at ``start``."""
        total = 0
        cx, cy = start
        for tx, ty in route:
            total += abs(tx - cx) + abs(ty - cy)
            cx, cy = tx, ty
        return total

    @staticmethod
    def estimate_ticks(length, speed):
        """Return the number of ticks needed to cover ``length`` at ``speed``."""
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(length / speed)

    @staticmethod
    def random_road_point(rng=random):
        """Return a random point in the middle of a street block.

        The point lies on a street but is not an intersection, so riders do
        not spawn on restaurant or customer locations.

        Args:
            rng: Random generator object (module or random.Random instance).

        Returns:
            Tuple (x, y).
        """
        line = rng.randrange(0, MAP_SIZE // GRID_STEP + 1) * GRID_STEP
        offset = rng.choice([50 + GRID_STEP * k for k in range(MAP_SIZE // GRID_STEP)])
        if rng.random() < 0.5:
            return offset, line
        return line, offset
