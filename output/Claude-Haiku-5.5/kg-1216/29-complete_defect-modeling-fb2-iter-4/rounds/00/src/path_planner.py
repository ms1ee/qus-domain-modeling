"""Grid-based path planning for riders on the 8x8 street network.

Streets are the cell-centre lines of the grid, so every waypoint produced by
the planner lies on a street. Routes are Manhattan paths made of at most one
turn per leg. Congested corners (corners already occupied by other riders)
are avoided when an alternative corner exists, which reduces path conflicts.
"""

import logging
import math

import globalvar
from location import GRID_DIMENSION, is_street_point

logger = logging.getLogger(__name__)


class PathPlanner:
    """Computes waypoint lists for rider movement on the grid.

    Attributes:
        grid_dimension: Number of grid cells per side (8).
    """

    def __init__(self, grid_dimension=GRID_DIMENSION):
        """Create a planner for a square grid.

        Args:
            grid_dimension: Number of cells along one axis.
        """
        self.grid_dimension = grid_dimension

    @staticmethod
    def is_on_street(point):
        """Return True if ``point`` lies on a street line.

        Args:
            point: Tuple ``(x, y)``.
        """
        return is_street_point(point[0], point[1])

    @staticmethod
    def _congestion(point):
        """Count riders currently standing exactly on ``point``.

        Args:
            point: Tuple ``(x, y)``.

        Returns:
            Number of riders at that coordinate.
        """
        riders = globalvar.get_value("riders") or []
        return sum(1 for rider in riders if (rider.x, rider.y) == point)

    def plan_leg(self, start, goal):
        """Plan a single leg from ``start`` to ``goal``.

        Straight-line movement is used when both points share an x or y
        coordinate. Otherwise a single right-angle turn is planned. The
        corner is chosen to prefer street points and low congestion; ties
        go to horizontal-first movement.

        Args:
            start: Tuple ``(x, y)`` of the current position.
            goal: Tuple ``(x, y)`` of the destination.

        Returns:
            A tuple ``(waypoints, special_case)`` where ``waypoints`` is a
            list of ``(x, y)`` points ending with ``goal`` and
            ``special_case`` is True when the goal is directly above or
            below the start (same x, different y).
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [(gx, gy)], (sx == gx and sy != gy)

        corner_h = (gx, sy)  # move horizontally first
        corner_v = (sx, gy)  # move vertically first
        candidates = sorted(
            [corner_h, corner_v],
            key=lambda c: (not self.is_on_street(c), self._congestion(c)),
        )
        return [candidates[0], (gx, gy)], False

    def plan_route(self, start, stops):
        """Plan a multi-destination route visiting ``stops`` in order.

        Args:
            start: Tuple ``(x, y)`` of the starting position.
            stops: Iterable of ``(x, y)`` destinations.

        Returns:
            Flat list of waypoints covering every leg.
        """
        points = []
        current = start
        for stop in stops:
            legs, _ = self.plan_leg(current, stop)
            points.extend(legs)
            current = stop
        return points

    @staticmethod
    def route_distance(start, waypoints):
        """Return the Manhattan length of a route.

        Args:
            start: Tuple ``(x, y)`` of the starting position.
            waypoints: Ordered list of ``(x, y)`` points.

        Returns:
            Total distance as a float.
        """
        total = 0.0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    @staticmethod
    def estimate_ticks(distance, speed):
        """Estimate the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance in map units.
            speed: Rider speed in units per tick.

        Returns:
            Integer tick estimate (rounded up); 0 when speed is not positive.
        """
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
