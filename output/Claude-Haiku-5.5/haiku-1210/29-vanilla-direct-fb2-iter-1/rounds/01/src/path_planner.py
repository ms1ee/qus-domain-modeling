"""Grid-based path planning for riders on the 8x8 street grid.

Streets are the grid lines where x or y is a multiple of 100. The planner
moves a rider one unit at a time toward its target, preferring steps that
keep it on a street. When the rider is directly above or below (or beside)
its target, the single remaining axis is followed straight to the target;
this is the special "straight approach" case.

Movement is strictly monotonic: every step reduces the Manhattan distance to
the current destination. This guarantees termination and prevents deadlock
between riders, which are allowed to share positions without blocking one
another.
"""

from __future__ import annotations

import math
from typing import Iterable

from constants import CELL_SIZE

Point = tuple[int, int]


class PathPlanner:
    """Stateless helper that computes rider movement along the street grid."""

    @staticmethod
    def on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is a multiple of the cell size.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def street_distance(x: int, y: int) -> int:
        """Return the distance from a point to the nearest street line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Smallest distance to any horizontal or vertical street.
        """

        def offset(value: int) -> int:
            remainder = value % CELL_SIZE
            return min(remainder, CELL_SIZE - remainder)

        return min(offset(x), offset(y))

    @classmethod
    def is_special_location(cls, x: int, y: int) -> bool:
        """Return True if the point is off the street grid (special case).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when the point lies inside a cell rather than on a street.
        """
        return not cls.on_street(x, y)

    @classmethod
    def next_step(cls, x: int, y: int, tx: int, ty: int) -> Point:
        """Compute the next single-unit position toward a target.

        Candidate steps are the horizontal and vertical unit moves that
        reduce the distance to the target. Candidates landing on a street are
        preferred; otherwise the candidate closest to a street is chosen.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            The new ``(x, y)`` position after one unit of movement.
        """
        if (x, y) == (tx, ty):
            return (x, y)

        candidates: list[Point] = []
        if tx != x:
            candidates.append((x + (1 if tx > x else -1), y))
        if ty != y:
            candidates.append((x, y + (1 if ty > y else -1)))

        if len(candidates) == 1:
            return candidates[0]

        ranked = sorted(
            enumerate(candidates),
            key=lambda item: (
                not cls.on_street(*item[1]),
                cls.street_distance(*item[1]),
                item[0],
            ),
        )
        return ranked[0][1]

    @classmethod
    def advance(
        cls, x: int, y: int, tx: int, ty: int, speed: int
    ) -> tuple[int, int, bool, int]:
        """Move up to ``speed`` units toward a target during one tick.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            speed: Maximum units to move this tick.

        Returns:
            A tuple ``(new_x, new_y, arrived, units_moved)``.
        """
        moved = 0
        while moved < speed and (x, y) != (tx, ty):
            x, y = cls.next_step(x, y, tx, ty)
            moved += 1
        return x, y, (x, y) == (tx, ty), moved

    @classmethod
    def plan_route(cls, start: Point, stops: Iterable[Point]) -> list[Point]:
        """Compute every unit position visited while visiting stops in order.

        Multi-destination routes (e.g. restaurant then customer for each
        queued order) are followed sequentially without reordering.

        Args:
            start: Starting position.
            stops: Ordered destinations.

        Returns:
            List of visited points, beginning with ``start``.
        """
        x, y = start
        points: list[Point] = [(x, y)]
        for tx, ty in stops:
            while (x, y) != (tx, ty):
                x, y = cls.next_step(x, y, tx, ty)
                points.append((x, y))
        return points

    @staticmethod
    def ticks_for_route(points: list[Point], speed: int) -> int:
        """Estimate the number of ticks needed to traverse a planned route.

        Args:
            points: Route as returned by :meth:`plan_route`.
            speed: Rider speed in units per tick.

        Returns:
            Number of ticks, rounded up.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        steps = max(len(points) - 1, 0)
        return math.ceil(steps / speed) if steps else 0
