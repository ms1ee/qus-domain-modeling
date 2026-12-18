"""Grid-based path planning for the food delivery dispatch simulator.

The map is an 800x800 unit area divided into an 8x8 grid of 100x100 cells.
Streets run through the cell centers: every line with ``x % 100 == 50`` or
``y % 100 == 50`` is a street. Riders always move along these street lines,
so every route is made of axis-aligned segments that lie on streets.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
STREET_OFFSET = CELL_SIZE // 2

Point = Tuple[int, int]


def validate_coordinate(value: object) -> int:
    """Validate a single coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside the 0-800 range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
    return value


def validate_point(point: Sequence[object]) -> Point:
    """Validate an ``(x, y)`` pair and return it as a tuple of ints.

    Raises:
        ValueError: If the sequence does not contain exactly two coordinates
            or a coordinate is out of range.
        TypeError: If a coordinate is not an integer.
    """
    if len(point) != 2:
        raise ValueError(f"point must contain exactly 2 values, got {len(point)}")
    return (validate_coordinate(point[0]), validate_coordinate(point[1]))


def grid_index(value: int) -> int:
    """Return the grid cell index (0-7) that contains coordinate ``value``.

    Values at the upper map edge (800) are clamped into the last cell.
    """
    return min(max(int(value) // CELL_SIZE, 0), GRID_SIZE - 1)


def grid_center(value: int) -> int:
    """Convert a coordinate into the center coordinate of its grid cell.

    Implements ``center = (value // 100) * 100 + 50`` with edge clamping.
    """
    return grid_index(value) * CELL_SIZE + STREET_OFFSET


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street_line(coord: int) -> bool:
    """Return True if a fixed coordinate lies on a street line."""
    return coord % CELL_SIZE == STREET_OFFSET


@dataclass
class MapGrid:
    """Description of the 8x8 grid used for planning and display."""

    width: int = GRID_SIZE
    height: int = GRID_SIZE
    cell_size: int = CELL_SIZE


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Points visited after the start, in order.
        total_distance: Total Manhattan distance of the route in units.
        estimated_ticks: Estimated number of ticks at the planned speed.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: int = 0
    estimated_ticks: int = 0


class PathPlanner:
    """Plans axis-aligned routes along streets.

    Special cases:
        * Start and goal on the same vertical or horizontal line (the rider
          is directly above or below / beside the target): a straight route
          is returned.
        * Otherwise a single right-angle turn is used. The corner whose two
          segments lie on streets is preferred; ties prefer horizontal-first.

    Conflict and deadlock avoidance: riders never lock or block cells, and
    each rider's route is independent of the others, so two riders can share
    a street without waiting on each other. This makes deadlock impossible by
    construction.
    """

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.grid = MapGrid(width=grid_size, height=grid_size, cell_size=cell_size)

    @staticmethod
    def _segment_on_street(a: Point, b: Point) -> int:
        """Return 1 if the axis-aligned segment a->b lies on a street, else 0."""
        if a[1] == b[1]:
            return 1 if is_street_line(a[1]) else 0
        if a[0] == b[0]:
            return 1 if is_street_line(a[0]) else 0
        return 0

    def _street_score(self, a: Point, b: Point) -> int:
        """Score a path leg; higher means more of it runs along streets."""
        return self._segment_on_street(a, b)

    def plan(self, start: Sequence[int], goal: Sequence[int], speed: int = 1) -> Route:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Starting point ``(x, y)``.
            goal: Destination point ``(x, y)``.
            speed: Rider speed in units per tick, used for the time estimate.

        Returns:
            A Route whose waypoints exclude the start point and end at goal.
        """
        s = validate_point(start)
        g = validate_point(goal)
        if s == g:
            waypoints: List[Point] = []
        elif s[0] == g[0] or s[1] == g[1]:
            waypoints = [g]
        else:
            corner_h = (g[0], s[1])
            corner_v = (s[0], g[1])
            score_h = self._street_score(s, corner_h) + self._street_score(corner_h, g)
            score_v = self._street_score(s, corner_v) + self._street_score(corner_v, g)
            corner = corner_h if score_h >= score_v else corner_v
            waypoints = [corner, g]
        return self._make_route(s, waypoints, speed)

    def plan_multi(self, points: Sequence[Sequence[int]], speed: int = 1) -> Route:
        """Plan one continuous route through several destinations in order.

        Used for the rider's full trip: current position -> restaurant ->
        customer.

        Args:
            points: Ordered list of points; the first is the start.
            speed: Rider speed in units per tick.

        Returns:
            A Route covering all legs.

        Raises:
            ValueError: If fewer than one point is supplied.
        """
        if not points:
            raise ValueError("at least one point is required")
        current = validate_point(points[0])
        waypoints: List[Point] = []
        total = 0
        for raw in points[1:]:
            nxt = validate_point(raw)
            leg = self.plan(current, nxt, speed)
            waypoints.extend(leg.waypoints)
            total += leg.total_distance
            current = nxt
        ticks = math.ceil(total / speed) if speed > 0 else 0
        return Route(waypoints=waypoints, total_distance=total, estimated_ticks=ticks)

    def _make_route(self, start: Point, waypoints: List[Point], speed: int) -> Route:
        """Build a Route object with distance and time estimates."""
        points = [start] + list(waypoints)
        total = sum(manhattan(points[i], points[i + 1]) for i in range(len(points) - 1))
        ticks = math.ceil(total / speed) if speed > 0 else 0
        logger.debug("Planned route %s -> %s (distance %d)", start, waypoints, total)
        return Route(waypoints=list(waypoints), total_distance=total, estimated_ticks=ticks)
