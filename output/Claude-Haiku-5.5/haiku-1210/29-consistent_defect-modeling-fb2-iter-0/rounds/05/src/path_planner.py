"""Grid-based path planning on the city street network.

The map is an 8x8 grid of 100-unit cells. Points whose coordinates are both
multiples of 100 are restaurant/customer locations (street intersections).
Every other point on a grid line is a road. Routes are right-angle legs:
the rider first moves along its current road to the goal's column, then
turns onto the goal's street and moves to the goal.
"""

import logging
import math
from dataclasses import dataclass, field

from constants import CELL_SIZE, GRID_DIMENSION, MAP_SIZE, RIDER_SPEED

LOGGER = logging.getLogger(__name__)


@dataclass
class Route:
    """A planned route made of waypoints.

    Attributes:
        waypoints: Ordered points to visit, excluding the start point.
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
        self.map_size = min(MAP_SIZE, grid_dimension * cell_size)

    def is_street(self, x, y):
        """Return True if the point lies on a grid line (a road)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True if the point is a restaurant/customer grid point."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def snap_to_intersection(self, x, y):
        """Return the grid point at the floor of the given point.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            (x, y) with both coordinates floored to multiples of the cell size.
        """
        sx = max(0, min(self.map_size, (int(x) // self.cell_size) * self.cell_size))
        sy = max(0, min(self.map_size, (int(y) // self.cell_size) * self.cell_size))
        return sx, sy

    def plan(self, start, goal):
        """Plan a right-angle road route from ``start`` to ``goal``.

        The start point is used as-is, so a rider on any road point can be
        routed. The goal is snapped to its grid point. If the goal shares a
        row or column with the start, the route is a single straight leg.
        Otherwise it goes through one corner at (goal_x, start_y).

        Args:
            start: (x, y) current position.
            goal: (x, y) destination.

        Returns:
            List of waypoints from (exclusive) start to (inclusive) goal.
            Empty when the start and goal coincide.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = self.snap_to_intersection(*goal)
        if (sx, sy) == (gx, gy):
            return []
        waypoints = []
        if sx != gx and sy != gy:
            waypoints.append((gx, sy))
        waypoints.append((gx, gy))
        LOGGER.debug("Planned path %s -> %s with %d waypoints", (sx, sy), (gx, gy), len(waypoints))
        return waypoints

    def route_for(self, start, stops, speed=RIDER_SPEED):
        """Build a combined route that visits ``stops`` in order.

        Args:
            start: (x, y) starting position.
            stops: Sequence of (x, y) destinations.
            speed: Movement speed in units per tick.

        Returns:
            A Route with waypoints, total distance and estimated ticks.
        """
        position = (int(start[0]), int(start[1]))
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
