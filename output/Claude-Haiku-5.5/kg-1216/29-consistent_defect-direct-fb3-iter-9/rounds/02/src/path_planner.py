"""Grid-based path planning for riders.

The map is 800x800 units. Streets run along every grid line whose x or y
coordinate is a multiple of 100. Riders always travel along streets: they
move horizontally along a street first, then vertically, which produces
right-angle turns and straight-line movement.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
STREET_SPACING = 100


class PathPlanner:
    """Stateless helper providing street-aware movement and route planning."""

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point ``(x, y)``.
            b: Second point ``(x, y)``.

        Returns:
            ``|ax - bx| + |ay - by|``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def snap_to_street(value: int) -> int:
        """Snap a single coordinate to the nearest grid line within the map.

        Args:
            value: Coordinate to snap.

        Returns:
            The nearest multiple of 100 in the range 0..800.
        """
        snapped = (int(value) + STREET_SPACING // 2) // STREET_SPACING * STREET_SPACING
        return max(0, min(MAP_SIZE, snapped))

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True when the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True if x or y is a multiple of the street spacing.
        """
        return x % STREET_SPACING == 0 or y % STREET_SPACING == 0

    @staticmethod
    def _towards(value: int, target: int, speed: int) -> int:
        """Move ``value`` toward ``target`` by at most ``speed`` units.

        Args:
            value: Current coordinate.
            target: Desired coordinate.
            speed: Maximum step size.

        Returns:
            The new coordinate, never overshooting ``target``.
        """
        delta = target - value
        if abs(delta) <= speed:
            return target
        return value + speed if delta > 0 else value - speed

    @classmethod
    def next_step(cls, x: int, y: int, tx: int, ty: int, speed: int) -> Tuple[int, int, bool]:
        """Compute the next position of a rider on its way to a target.

        Movement rules:
            1. A rider that is off-street on both axes first snaps its
               y coordinate onto the nearest horizontal street.
            2. While on a horizontal street, the rider moves horizontally
               toward the target's x coordinate.
            3. Otherwise the rider moves vertically. If the rider is directly
               above or below the target (same x), the special-case flag is
               set.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            Tuple ``(new_x, new_y, special_case)``.
        """
        if (x, y) == (tx, ty):
            return x, y, False

        if x % STREET_SPACING != 0 and y % STREET_SPACING != 0:
            snapped_y = cls.snap_to_street(y)
            return x, cls._towards(y, snapped_y, speed), False

        if y % STREET_SPACING == 0 and x != tx:
            return cls._towards(x, tx, speed), y, False

        if y != ty:
            special = x == tx
            return x, cls._towards(y, ty, speed), special

        return cls._towards(x, tx, speed), y, False

    @classmethod
    def plan(cls, start: Point, goal: Point) -> List[Point]:
        """Return corner points of a street-following route from start to goal.

        The route goes horizontally first, then vertically, so every segment
        lies on a street.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            List of corner points including ``start`` and ``goal``.
        """
        if start == goal:
            return [start]
        if start[0] == goal[0] or start[1] == goal[1]:
            return [start, goal]
        return [start, (goal[0], start[1]), goal]

    @classmethod
    def plan_route(cls, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan one continuous route through several destinations in order.

        Args:
            start: Starting point.
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Concatenated corner points of the route.
        """
        points: List[Point] = [start]
        current = start
        for stop in stops:
            leg = cls.plan(current, stop)
            points.extend(leg[1:])
            current = stop
        return points

    @classmethod
    def path_length(cls, points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a corner-point route.

        Args:
            points: Corner points of the route.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        return sum(cls.manhattan(a, b) for a, b in zip(points, points[1:]))

    @classmethod
    def estimate_ticks(cls, points: Sequence[Point], speed: int) -> int:
        """Estimate how many ticks a route takes at a given speed.

        Args:
            points: Corner points of the route.
            speed: Units moved per tick (must be positive).

        Returns:
            Number of ticks, rounded up.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(cls.path_length(points) / speed)
