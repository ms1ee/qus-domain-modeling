"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of
100x100 cells. Street (road) points are those whose x or y coordinate lies
on a grid line (a multiple of 100). Restaurant and customer locations are
the centers of grid cells (``center = (v // 100) * 100 + 50``).

Routes are built from axis-aligned segments with at most one right-angle
turn per leg, preferring to travel along streets first.
"""

from __future__ import annotations

import functools
from typing import Iterable, List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
COORD_MIN = 0
COORD_MAX = MAP_SIZE
SAMPLE_STEP = 50


def is_valid_coordinate(value: object) -> bool:
    """Return True if ``value`` is an integer within the map bounds.

    Args:
        value: Candidate coordinate.

    Returns:
        ``True`` when the value is an int (not bool) in ``[0, 800]``.
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and COORD_MIN <= value <= COORD_MAX
    )


def is_on_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        ``True`` when ``x`` or ``y`` is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def to_cell_center(value: int) -> int:
    """Convert a raw coordinate to the center of its grid cell.

    Values outside the map are clamped to the nearest border cell.

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        The cell center coordinate ``(value // 100) * 100 + 50``.
    """
    index = min(max(int(value) // CELL_SIZE, 0), GRID_DIM - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(start: Point, points: Iterable[Point]) -> int:
    """Return the total Manhattan length of a polyline.

    Args:
        start: Starting point of the polyline.
        points: Successive waypoints after ``start``.

    Returns:
        Sum of Manhattan distances between consecutive points.
    """
    total = 0
    current = tuple(start)
    for point in points:
        total += manhattan(current, point)
        current = point
    return total


@functools.lru_cache(maxsize=None)
def road_points() -> Tuple[Point, ...]:
    """Return all sampled road points on the map.

    Returns:
        Tuple of points sampled every 50 units whose coordinates lie on a
        street.
    """
    return tuple(
        (x, y)
        for x in range(COORD_MIN, COORD_MAX + 1, SAMPLE_STEP)
        for y in range(COORD_MIN, COORD_MAX + 1, SAMPLE_STEP)
        if is_on_street(x, y)
    )


class PathPlanner:
    """Computes right-angle routes on the street grid.

    Attributes:
        prefers_streets: When True, routes first travel along the street the
            origin is standing on before turning toward the destination.
    """

    def __init__(self, prefers_streets: bool = True) -> None:
        """Create a planner.

        Args:
            prefers_streets: Whether to prioritize street travel.
        """
        self.prefers_streets = prefers_streets

    @staticmethod
    def is_direct(start: Point, goal: Point) -> bool:
        """Return True when the goal is directly above/below or left/right.

        This is the special case where no turn is required.

        Args:
            start: Origin point.
            goal: Destination point.

        Returns:
            ``True`` if the two points share an x or y coordinate.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan waypoints from ``start`` to ``goal``, excluding ``start``.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            List of waypoints ending at ``goal``. Empty when already there.
        """
        if start == goal:
            return []
        if self.is_direct(start, goal):
            return [goal]
        sx, sy = start
        gx, gy = goal
        if self.prefers_streets and sy % CELL_SIZE == 0:
            corner = (gx, sy)
        elif self.prefers_streets and sx % CELL_SIZE == 0:
            corner = (sx, gy)
        else:
            corner = (gx, sy)
        return [corner, goal]

    def plan_sequence(self, start: Point, targets: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting several destinations in order.

        Args:
            start: Starting position.
            targets: Destinations to visit in sequence.

        Returns:
            Concatenated waypoints (excluding ``start``).
        """
        path: List[Point] = []
        current = tuple(start)
        for target in targets:
            path.extend(self.plan(current, target))
            current = tuple(target)
        return path

    def route_length(self, start: Point, goal: Point) -> int:
        """Return the length of the planned route from start to goal.

        Args:
            start: Origin point.
            goal: Destination point.

        Returns:
            Total route length in map units.
        """
        return path_length(start, self.plan(start, goal))
