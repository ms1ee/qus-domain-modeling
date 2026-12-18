"""Grid-based path planning for rider movement.

The map is an 800x800 coordinate system with streets along every multiple
of 100. Riders always move along streets, turning only at intersections,
and never block each other, which keeps the movement deadlock-free.
"""

from typing import List, Tuple

import config

Point = Tuple[int, int]


class PathPlanner:
    """Pathfinding helper that prefers movement along streets."""

    @staticmethod
    def on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def _step_toward(current: int, target: int, speed: int) -> int:
        """Move a single axis value toward the target by at most ``speed``.

        Args:
            current: Current axis value.
            target: Desired axis value.
            speed: Maximum step size.
        """
        delta = target - current
        if abs(delta) <= speed:
            return target
        return current + speed if delta > 0 else current - speed

    @classmethod
    def next_position(cls, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Point:
        """Compute the rider's position after one tick of movement.

        Special cases:
            * Same column as target (directly above or below): move vertically.
            * Same row as target: move horizontally.
            * Otherwise, follow the street the rider is currently on, making
              a right-angle turn at the intersection.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            speed: Distance the rider may travel this tick.

        Returns:
            The new ``(x, y)`` position.
        """
        if (x, y) == (tx, ty):
            return x, y
        if x == tx:
            return x, cls._step_toward(y, ty, speed)
        if y == ty:
            return cls._step_toward(x, tx, speed), y
        if y % config.CELL_SIZE == 0:
            return cls._step_toward(x, tx, speed), y
        if x % config.CELL_SIZE == 0:
            return x, cls._step_toward(y, ty, speed)
        return cls._step_toward(x, tx, speed), y

    @classmethod
    def route_points(cls, sx: int, sy: int, tx: int, ty: int) -> List[Point]:
        """Return the street-following polyline from start to target.

        The route mirrors ``next_position``: horizontal first when the start
        lies on a horizontal street, otherwise vertical first.

        Args:
            sx: Start X coordinate.
            sy: Start Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            List of corner points beginning with the start point.
        """
        start = (sx, sy)
        end = (tx, ty)
        if sy % config.CELL_SIZE == 0:
            corner = (tx, sy)
        else:
            corner = (sx, ty)
        points = [start]
        if corner != start and corner != end:
            points.append(corner)
        points.append(end)
        return points
