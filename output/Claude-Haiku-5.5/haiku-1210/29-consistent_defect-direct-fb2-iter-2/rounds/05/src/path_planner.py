"""Grid-based street pathfinding for the food delivery simulator.

Coordinate system: an 800x800 unit map divided into 8x8 cells of 100 units.
Streets lie on the grid lines (multiples of 100). Restaurant and customer
locations are intersections (both coordinates multiples of 100). Riders
always travel along streets: at any time at least one of their coordinates
is a multiple of CELL_SIZE.
"""

import logging
from typing import List, Sequence, Tuple

logger = logging.getLogger("dispatch.path")

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 cells per axis
INPUT_MIN = 0
INPUT_MAX = 1000


def clamp(value: int, low: int, high: int) -> int:
    """Clamp ``value`` into the closed interval [low, high]."""
    return max(low, min(high, value))


def snap_to_grid(x: int, y: int) -> Point:
    """Convert raw coordinates to the top-left corner of their grid cell.

    The result is clamped to the map boundaries (0..MAP_SIZE).

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        A tuple ``(snapped_x, snapped_y)`` of multiples of CELL_SIZE.
    """
    sx = clamp(int(x) // CELL_SIZE * CELL_SIZE, 0, MAP_SIZE)
    sy = clamp(int(y) // CELL_SIZE * CELL_SIZE, 0, MAP_SIZE)
    return sx, sy


def is_on_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line)."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Computes street-following routes between grid points.

    Routes prefer straight segments along streets and use at most one
    right-angle turn per leg. A rider moving directly above or below its
    target (same column or row) takes a single straight segment, which is
    the "special case" of the planner.
    """

    @staticmethod
    def is_special_case(start: Sequence[int], goal: Sequence[int]) -> bool:
        """Return True when start and goal share a column or row.

        Such targets are reached by a straight segment with no turn.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def plan(start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        The route begins with horizontal movement when the start lies on a
        horizontal street, otherwise vertical movement, so the path always
        stays on streets.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            List of waypoints including both ``start`` and ``goal``.
        """
        s = (int(start[0]), int(start[1]))
        g = (int(goal[0]), int(goal[1]))
        if s == g:
            return [s]
        if PathPlanner.is_special_case(s, g):
            return [s, g]
        if s[1] % CELL_SIZE == 0:
            corner = (g[0], s[1])
        else:
            corner = (s[0], g[1])
        return [s, corner, g]

    @staticmethod
    def plan_multi(start: Sequence[int], stops: Sequence[Sequence[int]]) -> List[Point]:
        """Plan a continuous route through several destinations in order.

        Args:
            start: Starting point (e.g. the rider's position).
            stops: Ordered destinations (e.g. restaurant, then customer).

        Returns:
            Combined waypoint list without duplicated joints.
        """
        current = (int(start[0]), int(start[1]))
        points: List[Point] = [current]
        for stop in stops:
            segment = PathPlanner.plan(current, stop)
            points.extend(segment[1:])
            current = points[-1]
        return points

    @staticmethod
    def route_length(points: Sequence[Sequence[int]]) -> int:
        """Return the total street length of a waypoint list."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += manhattan(a, b)
        return total
