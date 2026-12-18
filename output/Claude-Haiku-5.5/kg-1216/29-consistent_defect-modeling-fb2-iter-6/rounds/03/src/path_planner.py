"""Grid-based path planning on the 800x800 street map.

Streets are the grid lines where x or y is a multiple of 100. Routes are
built from axis-aligned segments that prefer to run along these streets,
with right-angle turns at intersections.
"""

from __future__ import annotations

import logging
from typing import Iterable

from order_model import GRID_CELL_SIZE

logger = logging.getLogger(__name__)

Point = tuple[int, int]


class Route:
    """An ordered list of waypoints a rider must visit.

    Attributes:
        waypoints: Points to reach in order (the start point is not included).
        current_index: Index of the waypoint currently being approached.
    """

    def __init__(self, waypoints: Iterable[Point]) -> None:
        self.waypoints: list[Point] = [(int(p[0]), int(p[1])) for p in waypoints]
        self.current_index: int = 0

    def current_target(self) -> Point | None:
        """Return the waypoint being approached, or None when finished."""
        if self.current_index < len(self.waypoints):
            return self.waypoints[self.current_index]
        return None

    def advance(self) -> None:
        """Mark the current waypoint as reached."""
        self.current_index += 1

    @property
    def finished(self) -> bool:
        """True when every waypoint has been reached."""
        return self.current_index >= len(self.waypoints)

    def __len__(self) -> int:
        return len(self.waypoints)


class PathPlanner:
    """Plans right-angle, street-preferring routes between grid points.

    Attributes:
        prioritize_streets: When True, corners that keep both legs on streets
            are preferred over other valid corners.
    """

    def __init__(self, prioritize_streets: bool = True) -> None:
        self.prioritize_streets = prioritize_streets

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True when start and goal share a row or column.

        This is the "directly above or below" special case: the rider moves
        in a single straight line with no turn.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def _segment_on_street(a: Point, b: Point) -> bool:
        """Return True if the axis-aligned segment a-b lies on a street."""
        if a[0] == b[0]:
            return a[0] % GRID_CELL_SIZE == 0
        if a[1] == b[1]:
            return a[1] % GRID_CELL_SIZE == 0
        return False

    def plan(self, start: Point, goal: Point) -> Route:
        """Compute a route from ``start`` to ``goal``.

        Args:
            start: Current position (x, y).
            goal: Target position (x, y).

        Returns:
            A Route whose waypoints end at ``goal``. Empty when already there.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return Route([])
        if self.is_straight(start, goal):
            logger.debug("Special case: straight move %s -> %s", start, goal)
            return Route([goal])

        corner_horizontal_first = (goal[0], start[1])
        corner_vertical_first = (start[0], goal[1])
        if self.prioritize_streets:
            for corner in (corner_horizontal_first, corner_vertical_first):
                if (self._segment_on_street(start, corner)
                        and self._segment_on_street(corner, goal)):
                    return Route([corner, goal])
        return Route([corner_horizontal_first, goal])

    def plan_multi(self, start: Point, stops: Iterable[Point]) -> Route:
        """Chain routes through several stops in the given order.

        Used for the continuous path rider -> restaurant -> customer.

        Args:
            start: Starting position.
            stops: Ordered list of destinations.

        Returns:
            A single Route covering all legs.
        """
        waypoints: list[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            leg = self.plan(current, stop)
            waypoints.extend(leg.waypoints)
            current = (int(stop[0]), int(stop[1]))
        return Route(waypoints)

    @staticmethod
    def path_length(points: list[Point]) -> int:
        """Return the total Manhattan length of a polyline."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total
