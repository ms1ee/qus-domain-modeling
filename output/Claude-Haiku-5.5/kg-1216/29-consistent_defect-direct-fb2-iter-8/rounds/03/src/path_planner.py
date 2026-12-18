"""Grid-based path planning along the street network.

The map is 800x800 units divided into 100x100 cells. Streets lie on the grid
lines (x or y is a multiple of 100); restaurant and customer locations are
street intersections. Routes are made of axis-aligned segments, which keeps
every rider on the streets.
"""

import logging
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class PathPlanner:
    """Pathfinding helper that produces right-angle, street-following routes."""

    MAP_SIZE = 800
    CELL_SIZE = 100

    @classmethod
    def is_street_point(cls, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % cls.CELL_SIZE == 0 or y % cls.CELL_SIZE == 0

    @classmethod
    def is_intersection(cls, x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return x % cls.CELL_SIZE == 0 and y % cls.CELL_SIZE == 0

    @classmethod
    def plan(cls, start: Point, goal: Point) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        The start point itself is not included. Straight-line moves are used
        when the rider is directly above/below or beside the target (the
        "special case"). Otherwise a single right-angle turn is made, choosing
        the corner that keeps the first leg on a street.

        Args:
            start: Current ``(x, y)`` position.
            goal: Destination ``(x, y)`` position (an intersection).

        Returns:
            Ordered list of waypoints ending at ``goal``; empty if already there.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            # Directly above/below or beside the target: straight movement.
            return [(gx, gy)]
        if sy % cls.CELL_SIZE == 0:
            corner = (gx, sy)
        elif sx % cls.CELL_SIZE == 0:
            corner = (sx, gy)
        else:
            logger.warning("Rider at off-street position %s; using fallback route", start)
            corner = (gx, sy)
        return [corner, (gx, gy)]

    @classmethod
    def plan_multi(cls, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in order.

        Args:
            start: Starting ``(x, y)`` position.
            stops: Ordered destinations, e.g. restaurant then customer.

        Returns:
            Concatenated waypoint list (start excluded).
        """
        points: List[Point] = []
        current = start
        for stop in stops:
            points.extend(cls.plan(current, stop))
            current = stop
        return points

    @staticmethod
    def route_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
