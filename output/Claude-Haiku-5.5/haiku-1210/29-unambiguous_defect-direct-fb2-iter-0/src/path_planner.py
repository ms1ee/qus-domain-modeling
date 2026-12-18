"""Grid-based path planning for riders on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Points where both coordinates are
multiples of 100 are restaurant/customer locations (street intersections).
Grid lines (x or y is a multiple of 100) are streets. Riders travel along
streets using axis-aligned segments. A rider that starts inside a block
first moves horizontally to the nearest street column.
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
    def _nearest_hundred(value):
        """Return the nearest multiple of 100 within 0-800 (ties round up)."""
        snapped = ((value + GRID_STEP // 2) // GRID_STEP) * GRID_STEP
        return min(max(snapped, 0), MAP_SIZE)

    @staticmethod
    def _segment_ok(ax, ay, bx, by):
        """Return True if the axis-aligned segment a->b lies on a street."""
        if ax == bx:
            return ax % GRID_STEP == 0
        if ay == by:
            return ay % GRID_STEP == 0
        return False

    @classmethod
    def _street_route(cls, sx, sy, gx, gy):
        """Plan a route from a point already on a street to a goal.

        Args:
            sx, sy: Start point on a street.
            gx, gy: Goal point on a street.

        Returns:
            List of waypoints excluding the start; last element is the goal.

        Raises:
            ValueError: If no street-following route exists.
        """
        start = (sx, sy)
        goal = (gx, gy)
        if start == goal:
            return []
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
    def plan(cls, sx, sy, gx, gy):
        """Plan a route from (sx, sy) to (gx, gy).

        If the start lies inside a block (on neither a horizontal nor a
        vertical street), the rider first moves horizontally to the nearest
        street column, then follows streets with at most one right-angle turn.

        Args:
            sx, sy: Start coordinates.
            gx, gy: Goal coordinates (must be on a street).

        Returns:
            List of (x, y) waypoints excluding the start. Empty when the start
            equals the goal.

        Raises:
            ValueError: If a point is out of bounds, the goal is off-street,
                or no route exists.
        """
        for px, py in ((sx, sy), (gx, gy)):
            if not cls.in_bounds(px, py):
                raise ValueError(f"point ({px}, {py}) is out of bounds")
        if not cls.is_on_road(gx, gy):
            raise ValueError(f"goal ({gx}, {gy}) is not on a street")

        prefix = []
        if not cls.is_on_road(sx, sy):
            snapped_x = cls._nearest_hundred(sx)
            prefix = [(snapped_x, sy)]
            sx = snapped_x
        if (sx, sy) == (gx, gy):
            return prefix
        return prefix + cls._street_route(sx, sy, gx, gy)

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

        The point is not a restaurant location; it lies inside a block at a
        grid-cell centre-style offset, so riders never spawn on intersections.

        Args:
            rng: Random generator object (module or random.Random instance).

        Returns:
            Tuple (x, y).
        """
        cell_x = rng.randrange(0, MAP_SIZE // GRID_STEP)
        cell_y = rng.randrange(0, MAP_SIZE // GRID_STEP)
        return cell_x * GRID_STEP + 50, cell_y * GRID_STEP + 50
