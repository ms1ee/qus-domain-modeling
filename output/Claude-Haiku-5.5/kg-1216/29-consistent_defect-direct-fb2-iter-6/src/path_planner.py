"""Grid-based path planning for riders on the 8x8 street map.

The map is 800x800 units with streets on every multiple of 100. A point is on
a street when its x or y coordinate is a multiple of 100. Riders only travel
along streets, using right-angle turns at intersections.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("dispatch.path_planner")

GRID_CELL = 100
MAP_SIZE = 800

Point = tuple[int, int]


def _step(current: int, target: int, speed: int) -> int:
    """Move ``current`` toward ``target`` by at most ``speed`` without overshoot.

    Args:
        current: Current coordinate value on one axis.
        target: Desired coordinate value on the same axis.
        speed: Maximum distance to move this call (must be positive).

    Returns:
        The new coordinate value.
    """
    diff = target - current
    if abs(diff) <= speed:
        return target
    return current + speed if diff > 0 else current - speed


class PathPlanner:
    """Static helpers for street-constrained movement and route construction."""

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point as ``(x, y)``.
            b: Second point as ``(x, y)``.

        Returns:
            ``|ax - bx| + |ay - by|``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % GRID_CELL == 0 or y % GRID_CELL == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection (restaurant/customer spot).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % GRID_CELL == 0 and y % GRID_CELL == 0

    @staticmethod
    def is_directly_aligned(x: int, y: int, tx: int, ty: int) -> bool:
        """Return True if the rider is directly above/below or left/right of the target.

        Args:
            x: Rider x coordinate.
            y: Rider y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
        """
        return x == tx or y == ty

    @classmethod
    def plan_route(cls, start: Point, goal: Point) -> list[Point]:
        """Plan a right-angle street route from ``start`` to ``goal``.

        If the points are aligned, a straight segment is used. Otherwise a
        single corner is inserted. The corner is chosen so that the first leg
        stays on the street the rider is currently on, which prioritises
        movement along existing streets.

        Args:
            start: Starting point ``(x, y)``.
            goal: Destination point ``(x, y)``.

        Returns:
            Waypoints after ``start``, ending with ``goal``. Empty if already there.
        """
        x, y = start
        tx, ty = goal
        if (x, y) == (tx, ty):
            return []
        if x == tx or y == ty:
            return [(tx, ty)]
        corner = (tx, y) if y % GRID_CELL == 0 else (x, ty)
        return [corner, (tx, ty)]

    @classmethod
    def full_route(cls, start: Point, stops: list[Point]) -> list[Point]:
        """Build a continuous route visiting ``stops`` in order from ``start``.

        Args:
            start: Starting point ``(x, y)``.
            stops: Ordered list of destinations.

        Returns:
            All waypoints after ``start`` in visiting order.
        """
        points: list[Point] = []
        current = start
        for stop in stops:
            points.extend(cls.plan_route(current, stop))
            current = stop
        return points

    @staticmethod
    def next_position(x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the rider's position after one tick of movement.

        Movement is axis-aligned and never leaves the street network:

        * Directly above/below the target: move vertically.
        * On a horizontal street (``y`` multiple of 100): move horizontally first.
        * Otherwise the rider is on a vertical street: move vertically first.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum units to move this tick.

        Returns:
            The new ``(x, y)`` position.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if (x, y) == (tx, ty):
            return x, y
        if x == tx:
            return x, _step(y, ty, speed)
        if y == ty:
            return _step(x, tx, speed), y
        if y % GRID_CELL == 0:
            return _step(x, tx, speed), y
        return x, _step(y, ty, speed)
