"""Grid-based path planning for the food delivery dispatch simulator.

The map is an 8x8 grid of 100x100 unit cells covering an 800x800 coordinate
system. Streets run along the grid lines (coordinates that are multiples of
100) and along the cell centre lines (coordinates with ``value % 100 == 50``).
Every route is composed of axis-aligned segments that follow streets whenever
possible.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

logger = logging.getLogger("dispatch.path")

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
CELL_CENTER_OFFSET = CELL_SIZE // 2

Point = Tuple[int, int]


def to_cell_center(value: int) -> int:
    """Convert a single raw coordinate into the centre of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``. Values equal to the map
    edge (800) are clamped into the last cell.

    Args:
        value: Raw integer coordinate in the range 0-800.

    Returns:
        The coordinate of the cell centre along that axis.
    """
    index = min(max(int(value), 0) // CELL_SIZE, GRID_SIZE - 1)
    return index * CELL_SIZE + CELL_CENTER_OFFSET


def is_street_coordinate(value: int) -> bool:
    """Return True if a single coordinate lies on a street line.

    Street lines are the grid lines (multiples of 100) and the cell centre
    lines (value % 100 == 50).
    """
    remainder = value % CELL_SIZE
    return remainder == 0 or remainder == CELL_CENTER_OFFSET


def is_street_point(point: Point) -> bool:
    """Return True if a point lies on at least one street."""
    return is_street_coordinate(point[0]) or is_street_coordinate(point[1])


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan (street-following) distance between two points."""
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


def _as_point(value: Sequence[int]) -> Point:
    """Validate and normalise a coordinate pair into an integer tuple."""
    if len(value) != 2:
        raise ValueError(f"A point needs exactly two coordinates, got {value!r}")
    x, y = int(value[0]), int(value[1])
    for coord in (x, y):
        if not 0 <= coord <= MAP_SIZE:
            raise ValueError(f"Coordinate {coord} outside 0-{MAP_SIZE}")
    return (x, y)


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered points to visit, excluding the starting point.
        total_distance: Total Manhattan length of the route.
        estimated_ticks: Estimated number of ticks needed at the given speed.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0


class PathPlanner:
    """Plans axis-aligned routes on the street grid.

    Movement is always along streets (segments are horizontal or vertical).
    When the start and goal are not aligned, two L-shaped candidate routes
    exist; the one whose segments run along streets is preferred. Riders move
    independently and never block one another, so the planner cannot create
    waiting cycles and therefore cannot deadlock.
    """

    def __init__(self, prefer_streets: bool = True) -> None:
        """Create a planner.

        Args:
            prefer_streets: When True, choose the L-shaped corner whose
                segments lie on street lines.
        """
        self.prefer_streets = prefer_streets

    def plan(self, start: Sequence[int], goal: Sequence[int], speed: int = 1) -> Route:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Starting point (x, y).
            goal: Destination point (x, y).
            speed: Rider speed in units per tick, used for the time estimate.

        Returns:
            A Route whose waypoints end at ``goal``.
        """
        start_pt = _as_point(start)
        goal_pt = _as_point(goal)
        waypoints = self._waypoints(start_pt, goal_pt)
        return self._build(start_pt, waypoints, speed)

    def plan_multi(
        self, start: Sequence[int], goals: Sequence[Sequence[int]], speed: int = 1
    ) -> Route:
        """Plan a continuous route through several destinations in order.

        Used for the restaurant-then-customer path of an order.

        Args:
            start: Starting point (x, y).
            goals: Ordered destinations.
            speed: Rider speed in units per tick.

        Returns:
            A Route covering all legs.
        """
        origin = _as_point(start)
        current = origin
        waypoints: List[Point] = []
        for goal in goals:
            goal_pt = _as_point(goal)
            waypoints.extend(self._waypoints(current, goal_pt))
            current = goal_pt
        return self._build(origin, waypoints, speed)

    def _waypoints(self, start: Point, goal: Point) -> List[Point]:
        """Compute the waypoint list for a single leg."""
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            # Special case: directly above/below or beside the target.
            return [goal]
        return [self._choose_corner(start, goal), goal]

    def _choose_corner(self, start: Point, goal: Point) -> Point:
        """Pick the L-shaped corner whose segments follow streets best."""
        horizontal_first = (goal[0], start[1])
        vertical_first = (start[0], goal[1])
        if not self.prefer_streets:
            return horizontal_first
        score_h = int(is_street_coordinate(start[1])) + int(is_street_coordinate(goal[0]))
        score_v = int(is_street_coordinate(goal[1])) + int(is_street_coordinate(start[0]))
        return horizontal_first if score_h >= score_v else vertical_first

    @staticmethod
    def _build(start: Point, waypoints: Sequence[Point], speed: int) -> Route:
        """Assemble a Route, computing its distance and time estimate."""
        total = 0.0
        previous = start
        for point in waypoints:
            total += manhattan(previous, point)
            previous = point
        ticks = 0 if total == 0 else math.ceil(total / max(int(speed), 1))
        return Route(list(waypoints), float(total), ticks)
