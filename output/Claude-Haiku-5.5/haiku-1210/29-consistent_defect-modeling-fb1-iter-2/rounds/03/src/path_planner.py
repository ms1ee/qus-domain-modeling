"""Grid-based path planning for delivery riders.

The city is an 800x800 unit map divided into 8x8 cells of 100 units each.
Streets lie on grid lines (x or y is a multiple of 100). Restaurants and
customers sit on intersections (both coordinates are multiples of 100).
Routes are axis-aligned, right-angled polylines that stay on streets.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8

Point = tuple[int, int]


class PathPlanner:
    """Computes street-following routes between two map points.

    Attributes:
        prioritize_streets: When True, the planner chooses the L-shaped
            route whose segments all lie on streets.
    """

    def __init__(self, prioritize_streets: bool = True) -> None:
        """Create a planner.

        Args:
            prioritize_streets: Whether to prefer street-aligned routes.
        """
        self.prioritize_streets = prioritize_streets

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True if ``goal`` is directly above/below or left/right.

        This is the special case of a straight-line movement along one
        street, which the rider flags through ``special_case``.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    def plan_route(self, start: Point, goal: Point) -> list[Point]:
        """Plan a right-angle route from ``start`` to ``goal``.

        The returned waypoints exclude ``start`` and end with ``goal``.

        Args:
            start: Current ``(x, y)`` position.
            goal: Destination ``(x, y)`` position.

        Returns:
            Ordered list of corner points. Empty if already at the goal.
        """
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal

        if sx == gx or sy == gy:
            # Special case: directly above/below or beside the target.
            chosen = [goal]
        else:
            horizontal_first = [(gx, sy), goal]
            vertical_first = [(sx, gy), goal]
            if self.prioritize_streets:
                a_ok = sy % CELL_SIZE == 0 and gx % CELL_SIZE == 0
                b_ok = sx % CELL_SIZE == 0 and gy % CELL_SIZE == 0
                if a_ok:
                    chosen = horizontal_first
                elif b_ok:
                    chosen = vertical_first
                else:
                    logger.warning(
                        "Start %s is off-street; using fallback route.", start
                    )
                    chosen = horizontal_first
            else:
                chosen = horizontal_first
        return self._clean(start, chosen)

    @staticmethod
    def route_length(start: Point, waypoints: list[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            start: Starting position of the route.
            waypoints: Corner points as returned by :meth:`plan_route`.

        Returns:
            Total number of units travelled.
        """
        total = 0
        prev = start
        for point in waypoints:
            total += abs(point[0] - prev[0]) + abs(point[1] - prev[1])
            prev = point
        return total

    @staticmethod
    def _clean(start: Point, points: list[Point]) -> list[Point]:
        """Remove zero-length segments and the start point from a route."""
        result: list[Point] = []
        prev = start
        for point in points:
            if point != prev:
                result.append(point)
                prev = point
        return result
