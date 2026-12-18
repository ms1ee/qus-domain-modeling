"""Grid-based path planning for riders.

The map is an 8x8 grid of 100x100 cells (800x800 units). Streets are the grid
lines where the x or y coordinate is a multiple of 100. Restaurants and
customers sit on street intersections. The planner moves riders one unit at a
time, preferring movement along streets, and supports right-angle turns.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


@dataclass
class Route:
    """A planned route through a sequence of waypoints.

    Attributes:
        waypoints: Ordered unit-step points from the start to the final waypoint
            (the start point is included as the first element).
        total_distance: Number of unit steps in the route.
        estimated_ticks: Ticks needed at the rider's speed to finish the route.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: int = 0
    estimated_ticks: int = 0


class PathPlanner:
    """Computes street-based unit-step movement on the city grid."""

    MAX_STEPS = 10000

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a planner.

        Args:
            grid_size: Number of cells per side (8 for the 8x8 grid).
            cell_size: Size of one cell in coordinate units (100).
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    @staticmethod
    def _sign(value: int) -> int:
        """Return 1 for positive values and -1 otherwise."""
        return 1 if value > 0 else -1

    def nearest_street(self, value: int) -> int:
        """Return the nearest street line coordinate to ``value``.

        Args:
            value: A single coordinate (x or y).

        Returns:
            The closest multiple of ``cell_size`` within the map bounds.
        """
        cs = self.cell_size
        base = (value // cs) * cs
        candidate = base if value - base <= cs // 2 else base + cs
        return min(max(candidate, 0), self.map_size)

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if (x, y) is a street intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def next_step(self, x: int, y: int, tx: int, ty: int) -> Tuple[int, int, bool]:
        """Compute the next unit step from (x, y) toward (tx, ty).

        Movement rules, in priority order:
            1. Move horizontally when the rider is on a horizontal street.
            2. Move vertically when on a vertical street, or when directly
               above/below the target (special case).
            3. Otherwise the rider is off-street: snap vertically to the
               nearest horizontal street (special case).

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.

        Returns:
            Tuple (new_x, new_y, special_case) where ``special_case`` is True
            when the step was a special off-street correction.
        """
        if (x, y) == (tx, ty):
            return x, y, False

        cs = self.cell_size
        dx = tx - x
        dy = ty - y

        if dx != 0 and y % cs == 0:
            return x + self._sign(dx), y, False

        if dy != 0 and (x % cs == 0 or dx == 0):
            return x, y + self._sign(dy), False

        street_y = self.nearest_street(y)
        return x, y + self._sign(street_y - y), True

    def walk(self, start: Point, target: Point) -> List[Point]:
        """Return the unit-step points from ``start`` to ``target``.

        The start point is excluded; the target is included as the last point.
        A progress check and a step limit guard against deadlocks.

        Args:
            start: Starting coordinates.
            target: Destination coordinates.

        Returns:
            List of visited points after the start.
        """
        points: List[Point] = []
        x, y = start
        steps = 0
        while (x, y) != tuple(target):
            nx, ny, _ = self.next_step(x, y, target[0], target[1])
            if (nx, ny) == (x, y):
                logger.warning("Path planner made no progress from %s to %s",
                               (x, y), target)
                break
            x, y = nx, ny
            points.append((x, y))
            steps += 1
            if steps >= self.MAX_STEPS:
                logger.warning("Path planner exceeded step limit for %s", target)
                break
        return points

    def plan_route(self, start: Point, waypoints: List[Point], speed: int) -> Route:
        """Plan a route visiting ``waypoints`` in order.

        Args:
            start: Current rider position.
            waypoints: Ordered destinations (e.g. restaurant then customer).
            speed: Rider speed in units per tick.

        Returns:
            A Route with all unit-step points, total distance and tick estimate.
        """
        points: List[Point] = [tuple(start)]
        current = tuple(start)
        total = 0
        for waypoint in waypoints:
            segment = self.walk(current, tuple(waypoint))
            total += len(segment)
            points.extend(segment)
            current = tuple(waypoint)
        return Route(waypoints=points,
                     total_distance=total,
                     estimated_ticks=self.estimate_ticks(total, speed))

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Return the number of ticks needed to cover ``distance`` at ``speed``."""
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
