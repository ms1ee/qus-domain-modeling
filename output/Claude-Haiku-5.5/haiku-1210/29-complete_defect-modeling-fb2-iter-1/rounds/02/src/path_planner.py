"""Grid-based path planning for riders.

Routes are made of axis-aligned segments. Each non-aligned segment is
split at a single right-angle corner. Street-lying corners are preferred,
and corners currently occupied by other riders are avoided to reduce
conflicts.
"""

import math
from dataclasses import dataclass, field

from grid import Grid


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered list of ``(x, y)`` points after the start point.
        total_distance: Total Manhattan distance of the route.
        estimated_time: Estimated ticks needed at the planned speed.
    """

    waypoints: list = field(default_factory=list)
    total_distance: float = 0.0
    estimated_time: int = 0


class PathPlanner:
    """Computes street-following routes on the 8x8 grid.

    Attributes:
        prioritize_streets: When True, corners on street lines are preferred.
    """

    def __init__(self, prioritize_streets=True):
        """Create a planner.

        Args:
            prioritize_streets: Whether to prefer corners on streets.
        """
        self.prioritize_streets = prioritize_streets

    @staticmethod
    def is_aligned(start, goal):
        """Return True if start and goal share an x or y coordinate.

        Such pairs are the special case of a target directly above, below,
        left or right of the rider, and are traversed in a straight line.

        Args:
            start: ``(x, y)`` of the origin.
            goal: ``(x, y)`` of the destination.

        Returns:
            True for aligned points.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            Sum of absolute coordinate differences.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def plan_segment(self, start, goal, occupied=frozenset()):
        """Plan a single axis-aligned or L-shaped segment.

        Args:
            start: ``(x, y)`` origin.
            goal: ``(x, y)`` destination.
            occupied: Points currently occupied by other riders.

        Returns:
            List of waypoints ending with ``goal``.
        """
        if self.is_aligned(start, goal):
            return [goal]
        corners = [(goal[0], start[1]), (start[0], goal[1])]
        if self.prioritize_streets:
            corners.sort(
                key=lambda c: (
                    0 if Grid.is_street_point(c[0], c[1]) else 1,
                    1 if c in occupied else 0,
                )
            )
        return [corners[0], goal]

    def plan_route(self, start, stops, speed, occupied=frozenset()):
        """Plan a continuous route through one or more stops in order.

        Args:
            start: ``(x, y)`` starting point.
            stops: Ordered list of ``(x, y)`` destinations.
            speed: Rider speed in units per tick (used for time estimate).
            occupied: Points occupied by other riders.

        Returns:
            A Route describing the waypoints, distance and estimated time.
        """
        current = start
        waypoints = []
        total = 0.0
        for stop in stops:
            segment = self.plan_segment(current, stop, occupied)
            previous = current
            for point in segment:
                total += self.manhattan(previous, point)
                previous = point
            waypoints.extend(segment)
            current = stop
        estimated = math.ceil(total / speed) if speed > 0 else 0
        return Route(waypoints=waypoints, total_distance=float(total), estimated_time=estimated)
