"""Grid-based path planning for the food delivery dispatch simulator.

The map is an 800x800 unit area divided into an 8x8 grid of 100x100 cells.
Grid lines (coordinates that are multiples of 100) are streets. Routes are
built from axis-aligned segments with right-angle turns, preferring corners
whose legs lie on streets and avoiding corners occupied by other riders.
"""

from __future__ import annotations

import logging
import math
from typing import Iterable, List, Optional, Sequence, Tuple

logger = logging.getLogger("dispatch.path_planner")

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the valid map range [0, MAP_SIZE].

    Args:
        value: Raw coordinate value.

    Returns:
        Integer coordinate within the map bounds.
    """
    return max(0, min(MAP_SIZE, int(value)))


def grid_center(value: int) -> int:
    """Convert a single coordinate to the centre of its grid cell.

    Formula: ``center = (cell_index * 100) + 50`` where
    ``cell_index = min(value // 100, 7)``. The clamp keeps coordinate 800
    inside the last cell.

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        Centre coordinate of the containing cell (50, 150, ..., 750).
    """
    clamped = clamp_coordinate(value)
    index = min(clamped // CELL_SIZE, GRID_CELLS - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(point: Sequence[int]) -> Point:
    """Convert an ``(x, y)`` point to its grid cell centre.

    Args:
        point: Raw ``(x, y)`` coordinates.

    Returns:
        ``(center_x, center_y)`` tuple.
    """
    return (grid_center(point[0]), grid_center(point[1]))


def is_street_line(value: int) -> bool:
    """Return True if a fixed coordinate lies on a street (grid line)."""
    return value % CELL_SIZE == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan (street) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean(a: Sequence[int], b: Sequence[int]) -> float:
    """Return the Euclidean distance between two points.

    Implements ``sqrt((ax - bx)^2 + (ay - by)^2)``.
    """
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _segment_on_street(p: Point, q: Point) -> bool:
    """Return True if the axis-aligned segment p-q runs along a street."""
    if p == q:
        return False
    if p[0] == q[0]:
        return is_street_line(p[0])
    if p[1] == q[1]:
        return is_street_line(p[1])
    return False


class PathPlanner:
    """Grid-based route planner.

    Responsibilities:
        * Produce right-angle routes that prefer streets.
        * Handle special cases such as a target directly above or below.
        * Build multi-destination routes (e.g. restaurant then customer).
        * Reduce path conflicts by avoiding corners occupied by other riders.
    """

    @staticmethod
    def is_straight(start: Sequence[int], goal: Sequence[int]) -> bool:
        """Return True if start and goal share an x or y coordinate.

        This covers the special case where the target is directly above,
        below, left or right of the rider; movement is then a single line.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def straight_direction(start: Sequence[int], goal: Sequence[int]) -> Optional[str]:
        """Describe a straight-line relation between two points.

        Returns:
            ``"vertical"`` when directly above/below, ``"horizontal"`` when
            directly left/right, or ``None`` otherwise.
        """
        if (start[0], start[1]) == (goal[0], goal[1]):
            return None
        if start[0] == goal[0]:
            return "vertical"
        if start[1] == goal[1]:
            return "horizontal"
        return None

    @classmethod
    def plan(
        cls,
        start: Sequence[int],
        goal: Sequence[int],
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Plan a right-angle route from start to goal.

        Two candidate L-shaped routes are considered. The route whose legs
        lie on more streets wins; ties are broken by avoiding a corner that
        another rider currently occupies.

        Args:
            start: Current ``(x, y)`` position.
            goal: Target ``(x, y)`` position.
            occupied: Positions currently held by other riders.

        Returns:
            List of waypoints excluding the start point. The last element is
            the goal. An empty list means the start already equals the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if cls.is_straight(start, goal):
            logger.debug("Straight route %s -> %s", start, goal)
            return [goal]

        blocked = set(occupied) if occupied else set()
        sx, sy = start
        gx, gy = goal
        candidates = [(gx, sy), (sx, gy)]  # horizontal-first, vertical-first

        best_corner = candidates[0]
        best_key = None
        for index, corner in enumerate(candidates):
            street_legs = int(_segment_on_street(start, corner)) + int(
                _segment_on_street(corner, goal)
            )
            penalty = 1 if corner in blocked else 0
            key = (-street_legs, penalty, index)
            if best_key is None or key < best_key:
                best_key = key
                best_corner = corner
        return cls._build_route(start, best_corner, goal)

    @staticmethod
    def _build_route(start: Point, corner: Point, goal: Point) -> List[Point]:
        """Assemble waypoints for an L-shaped route, dropping zero-length legs."""
        route: List[Point] = []
        previous = start
        for point in (corner, goal):
            if point != previous:
                route.append(point)
                previous = point
        return route

    @classmethod
    def plan_sequence(
        cls,
        start: Sequence[int],
        stops: Sequence[Sequence[int]],
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Plan a continuous route visiting several stops in order.

        Used for multi-destination paths such as restaurant then customer.

        Args:
            start: Starting ``(x, y)`` position.
            stops: Ordered list of ``(x, y)`` destinations.
            occupied: Positions held by other riders.

        Returns:
            Concatenated waypoints (excluding the start point).
        """
        points: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            points.extend(cls.plan(current, target, occupied))
            current = target
        return points

    @staticmethod
    def route_length(start: Sequence[int], points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint list from start."""
        total = 0
        current = (int(start[0]), int(start[1]))
        for point in points:
            total += manhattan(current, point)
            current = point
        return total
