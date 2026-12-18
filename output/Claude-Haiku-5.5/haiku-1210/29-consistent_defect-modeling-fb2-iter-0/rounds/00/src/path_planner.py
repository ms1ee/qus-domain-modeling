"""Grid-based path planning on the city street network.

The map is an 8x8 grid of 100-unit cells. Intersections (points whose
coordinates are both multiples of 100) form a 9x9 lattice. Every lattice
edge is a street. Paths are built from right-angle legs that run along
streets, so riders never leave the road network.
"""

import logging
import math
from dataclasses import dataclass, field

from constants import CELL_SIZE, GRID_DIMENSION, MAP_SIZE, RIDER_SPEED

LOGGER = logging.getLogger(__name__)


@dataclass
class Route:
    """A planned route made of street intersections.

    Attributes:
        waypoints: Ordered intersections to visit, excluding the start point.
        total_distance: Total travelled distance in map units.
        estimated_time: Estimated travel time in ticks.
    """

    waypoints: list = field(default_factory=list)
    total_distance: int = 0
    estimated_time: int = 0


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans right-angle, street-following routes on the grid."""

    def __init__(self, grid_dimension=GRID_DIMENSION, cell_size=CELL_SIZE):
        """Create a planner for a grid of ``grid_dimension`` x ``grid_dimension`` cells.

        Args:
            grid_dimension: Number of cells along each axis.
            cell_size: Side length of one cell in map units.
        """
        self.grid_dimension = grid_dimension
        self.cell_size = cell_size
        self.map_size = grid_dimension * cell_size

    def is_street(self, x, y):
        """Return True if the point lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True if the point is a street intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def snap_to_intersection(self, x, y):
        """Return the intersection at the floor of the given point.

        Points already on an intersection are returned unchanged. Points in
        the middle of a street segment are floored to the segment's start.
        """
        sx = max(0, min(self.map_size, (int(x) // self.cell_size) * self.cell_size))
        sy = max(0, min(self.map_size, (int(y) // self.cell_size) * self.cell_size))
        return sx, sy

    @staticmethod
    def _axis_walk(start, goal, step):
        """Return intersections between ``start`` and ``goal`` along one axis.

        ``start`` and ``goal`` must share a row or column. The walk includes
        ``goal`` but not ``start``.
        """
        points = []
        x, y = start
        while x != goal[0]:
            x += step if goal[0] > x else -step
            points.append((x, y))
        while y != goal[1]:
            y += step if goal[1] > y else -step
            points.append((x, y))
        return points

    def plan(self, start, goal):
        """Plan a street route from ``start`` to ``goal``.

        Straight-line movement is used when the two points share a row or
        column (the rider is directly above or below the target). Otherwise
        the route goes horizontally to the goal's column and then vertically,
        using one right-angle turn.

        Args:
            start: (x, y) start point. Snapped to an intersection if needed.
            goal: (x, y) destination. Snapped to an intersection if needed.

        Returns:
            List of intersections from (exclusive) start to (inclusive) goal.
            Empty when the start and goal coincide.
        """
        start = self.snap_to_intersection(*start)
        goal = self.snap_to_intersection(*goal)
        if start == goal:
            return []
        corner = (goal[0], start[1])
        path = self._axis_walk(start, corner, self.cell_size)
        path.extend(self._axis_walk(corner, goal, self.cell_size))
        LOGGER.debug("Planned path %s -> %s with %d waypoints", start, goal, len(path))
        return path

    def route_for(self, start, stops, speed=RIDER_SPEED):
        """Build a combined route that visits ``stops`` in order.

        Args:
            start: (x, y) starting position.
            stops: Sequence of (x, y) destinations.
            speed: Movement speed in units per tick.

        Returns:
            A Route with waypoints, total distance and estimated ticks.
        """
        position = self.snap_to_intersection(*start)
        waypoints = []
        total = 0
        for stop in stops:
            leg = self.plan(position, stop)
            previous = position
            for point in leg:
                total += manhattan(previous, point)
                previous = point
            waypoints.extend(leg)
            position = self.snap_to_intersection(*stop)
        estimated = math.ceil(total / speed) if total and speed > 0 else 0
        return Route(waypoints=waypoints, total_distance=total, estimated_time=estimated)
