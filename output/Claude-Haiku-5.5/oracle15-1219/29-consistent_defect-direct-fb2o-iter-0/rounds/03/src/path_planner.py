"""Grid-based path planning for the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Streets are the grid
lines where ``x % 100 == 0`` or ``y % 100 == 0``. Restaurants and customers
are placed at the top-left corner of their cell (an intersection). Routes
always follow streets: movement is strictly horizontal or vertical and turns
are right angles.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
GRID_SIZE = 100
MAX_CELL_ORIGIN = MAP_SIZE - GRID_SIZE  # 700: the last cell's top-left corner
CELL_CENTER_OFFSET = GRID_SIZE // 2


def to_cell_origin(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values outside the map are clamped to ``[0, MAP_SIZE]`` first. A value of
    exactly ``800`` belongs to the last cell, so the result is clamped to 700.

    Args:
        value: Raw coordinate (0-800 expected).

    Returns:
        The cell origin, e.g. ``250 -> 200`` and ``800 -> 700``.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return min((clamped // GRID_SIZE) * GRID_SIZE, MAX_CELL_ORIGIN)


def cell_center(origin: int) -> int:
    """Return the centre coordinate of the cell whose origin is ``origin``.

    Implements ``center = (grid // 100) * 100 + 50``.
    """
    return (int(origin) // GRID_SIZE) * GRID_SIZE + CELL_CENTER_OFFSET


def is_street(point: Sequence[int]) -> bool:
    """Return ``True`` if ``point`` lies on a street (a grid line)."""
    x, y = point
    return x % GRID_SIZE == 0 or y % GRID_SIZE == 0


class PathPlanner:
    """Stateless helper that computes street-following routes."""

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def plan(start: Point, goal: Point) -> List[Point]:
        """Plan a right-angle street route from ``start`` to ``goal``.

        Rules:
          * If the start lies on a horizontal street, travel horizontally
            first, then vertically (corner ``(goal_x, start_y)``).
          * Otherwise (start on a vertical street), travel vertically first
            (corner ``(start_x, goal_y)``).

          Because the rule is re-evaluated from the rider's current position
          each tick, a rider that is partway through a leg keeps following the
          same street and never leaves the road network.
          Degenerate straight routes collapse to two points.

        Args:
            start: Current position.
            goal: Destination (an intersection).

        Returns:
            A list of waypoints starting with ``start`` and ending with ``goal``.
            The list has one element if start equals goal.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return [(sx, sy)]
        if sy % GRID_SIZE == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        if corner == (sx, sy) or corner == (gx, gy):
            return [(sx, sy), (gx, gy)]
        return [(sx, sy), corner, (gx, gy)]

    @staticmethod
    def route(points: Sequence[Point]) -> List[Point]:
        """Chain several planned legs into one continuous waypoint list.

        Args:
            points: Ordered list of stops, e.g. ``[rider, restaurant, customer]``.

        Returns:
            A single list of waypoints with duplicate joints removed.
        """
        if not points:
            return []
        result: List[Point] = [tuple(points[0])]
        for a, b in zip(points, points[1:]):
            leg = PathPlanner.plan(tuple(a), tuple(b))
            result.extend(leg[1:])
        return result

    @staticmethod
    def steps_needed(a: Sequence[int], b: Sequence[int], speed: int) -> int:
        """Estimate the number of ticks needed to travel from ``a`` to ``b``."""
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(PathPlanner.manhattan(a, b) / speed)
