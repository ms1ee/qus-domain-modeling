"""Grid-based path planning for the food delivery simulator.

The 800x800 map is divided into an 8x8 grid of 100x100 cells. The centre of
cell ``i`` along an axis is ``i * 100 + 50``. The centre lines form the
street network: a street runs along every centre line, so movement is always
axis-aligned, producing straight segments and right-angle turns.
"""

import logging
from typing import Iterable, List, Optional, Sequence, Set, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_CENTER_OFFSET = 50


def clamp(value: int, low: int, high: int) -> int:
    """Clamp ``value`` into the inclusive range ``[low, high]``.

    Args:
        value: Value to clamp.
        low: Lower bound.
        high: Upper bound.

    Returns:
        The clamped value.
    """
    return max(low, min(high, value))


def grid_center(value: int) -> int:
    """Convert a raw coordinate into the centre of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. Cell indices are clamped to
    the 8x8 grid so that the boundary value 800 maps to the last cell.

    Args:
        value: Raw integer coordinate (0-800).

    Returns:
        Centre coordinate of the containing cell.
    """
    cell = clamp(int(value) // CELL_SIZE, 0, GRID_DIM - 1)
    return cell * CELL_SIZE + CELL_CENTER_OFFSET


def to_center(point: Sequence[int]) -> Point:
    """Convert an ``(x, y)`` coordinate pair to its grid cell centre.

    Args:
        point: Raw coordinate pair.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (grid_center(point[0]), grid_center(point[1]))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(start: Point, waypoints: Iterable[Point]) -> int:
    """Return the total travelled distance along a list of waypoints.

    Args:
        start: Starting point.
        waypoints: Ordered list of waypoints.

    Returns:
        Sum of Manhattan distances between consecutive points.
    """
    total = 0
    current = start
    for point in waypoints:
        total += manhattan(current, point)
        current = point
    return total


def estimate_ticks(distance: int, speed: int) -> int:
    """Estimate the number of ticks needed to cover a distance.

    Args:
        distance: Distance in units.
        speed: Speed in units per tick (must be positive).

    Returns:
        Ceiling of ``distance / speed``.

    Raises:
        ValueError: If ``speed`` is not positive.
    """
    if speed <= 0:
        raise ValueError("speed must be positive")
    return -(-distance // speed)


class PathPlanner:
    """Computes axis-aligned routes over the street grid.

    Strategy:
        * Targets directly above/below/left/right of the start are reached by
          a straight move (special case, flagged as ``special_case``).
        * Otherwise an L-shaped route with one right-angle turn is used.
          The corner is chosen to avoid occupied points when possible.
        * Multi-stop routes are built by chaining the legs between stops.
    """

    def is_straight(self, start: Point, goal: Point) -> bool:
        """Return True when start and goal share an x or y street line.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            True if the move is a single straight segment.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def choose_corner(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Set[Point]] = None,
    ) -> Point:
        """Pick the corner point of an L-shaped route.

        The horizontal-first corner is preferred. If it is occupied by another
        rider and the vertical-first corner is free, the latter is used to
        avoid path conflicts.

        Args:
            start: Current position.
            goal: Target position.
            occupied: Points currently occupied by other riders.

        Returns:
            The corner point.
        """
        corner_h = (goal[0], start[1])
        corner_v = (start[0], goal[1])
        if occupied and corner_h in occupied and corner_v not in occupied:
            return corner_v
        return corner_h

    def plan(
        self,
        start: Sequence[int],
        goal: Sequence[int],
        occupied: Optional[Set[Point]] = None,
    ) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Starting point.
            goal: Destination point.
            occupied: Optional set of points occupied by other riders.

        Returns:
            Ordered waypoints after ``start`` ending at ``goal``. Empty when
            ``start`` already equals ``goal``.
        """
        s = (int(start[0]), int(start[1]))
        g = (int(goal[0]), int(goal[1]))
        if s == g:
            return []
        if self.is_straight(s, g):
            return [g]
        corner = self.choose_corner(s, g, occupied)
        return [corner, g]

    def plan_route(
        self,
        start: Sequence[int],
        stops: Iterable[Sequence[int]],
        occupied: Optional[Set[Point]] = None,
    ) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting point.
            stops: Ordered destinations (e.g. restaurant then customer).
            occupied: Optional set of points occupied by other riders.

        Returns:
            Concatenated waypoints for all legs.
        """
        route: List[Point] = []
        current: Point = (int(start[0]), int(start[1]))
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            route.extend(self.plan(current, target, occupied))
            current = target
        return route
