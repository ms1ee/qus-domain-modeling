"""Grid-based path planning for riders on the 8x8 street map.

Streets are the grid lines where an x or y coordinate is a multiple of
100. Riders prefer to travel along streets, make right-angle turns, and
move in straight lines. The planner is stateless and deterministic, so
riders never block or deadlock each other: riders may share a position.
"""

import logging
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

STREET_SPACING = 100
MAP_MIN = 0
MAP_MAX = 800
MAX_ROUTE_TICKS = 5000

Point = Tuple[int, int]


class PathPlanner:
    """Compute street-following movement for riders."""

    @staticmethod
    def is_on_street(value: int) -> bool:
        """Return True if a coordinate lies on a grid line (street)."""
        return value % STREET_SPACING == 0

    @staticmethod
    def nearest_street(value: int) -> int:
        """Return the nearest grid line to ``value`` clamped to the map.

        Args:
            value: Coordinate along one axis.

        Returns:
            Nearest multiple of 100 within 0-800.
        """
        snapped = (value + STREET_SPACING // 2) // STREET_SPACING * STREET_SPACING
        return max(MAP_MIN, min(MAP_MAX, snapped))

    @classmethod
    def _choose_axis(cls, x: int, y: int, tx: int, ty: int) -> Tuple[str, int]:
        """Pick the next axis to move along and the goal value on it.

        Rules, in order:
            1. Directly above/below the target: move along y.
            2. Already on the target row: move along x.
            3. On a horizontal street: move along x.
            4. On a vertical street: move along y.
            5. Off the street grid: snap to the nearest street first.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.

        Returns:
            Tuple ``(axis, goal)`` where axis is ``"x"`` or ``"y"``.
        """
        if x == tx:
            return "y", ty
        if y == ty:
            return "x", tx
        if cls.is_on_street(y):
            return "x", tx
        if cls.is_on_street(x):
            return "y", ty
        snap_x = cls.nearest_street(x)
        snap_y = cls.nearest_street(y)
        if abs(y - snap_y) <= abs(x - snap_x):
            return "y", snap_y
        return "x", snap_x

    @classmethod
    def next_position(cls, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Point:
        """Advance a rider by one tick toward a target.

        The rider travels up to ``speed`` units along the street network,
        possibly turning at intersections within the same tick, and never
        overshoots the target.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            New ``(x, y)`` position after one tick.
        """
        if speed <= 0:
            return x, y
        remaining = speed
        while remaining > 0 and (x, y) != (tx, ty):
            axis, goal = cls._choose_axis(x, y, tx, ty)
            if axis == "x":
                delta = goal - x
                step = min(remaining, abs(delta))
                if step == 0:
                    break
                x += step if delta > 0 else -step
            else:
                delta = goal - y
                step = min(remaining, abs(delta))
                if step == 0:
                    break
                y += step if delta > 0 else -step
            remaining -= step
        return x, y

    @classmethod
    def route(cls, start: Point, waypoints: Sequence[Point],
              speed: int) -> Tuple[List[Point], int]:
        """Simulate the tick-by-tick route through ordered waypoints.

        Args:
            start: Starting ``(x, y)`` position.
            waypoints: Ordered destinations, e.g. restaurant then customer.
            speed: Units moved per tick.

        Returns:
            Tuple ``(points, ticks)`` where ``points`` lists the position
            after every tick and ``ticks`` is the total number of ticks.
        """
        x, y = start
        points: List[Point] = []
        ticks = 0
        for tx, ty in waypoints:
            while (x, y) != (tx, ty):
                if ticks >= MAX_ROUTE_TICKS:
                    logger.warning("route simulation hit the tick limit")
                    return points, ticks
                x, y = cls.next_position(x, y, tx, ty, speed)
                ticks += 1
                points.append((x, y))
        return points, ticks
