"""Grid-based path planning on the 800x800 street map.

The map is divided into 100x100 unit cells. Lines whose x or y coordinate is
a multiple of 100 are streets. Riders move along streets, preferring
horizontal movement first when they are on a horizontal street, and only
turn at street intersections.
"""

import math
from dataclasses import dataclass
from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100

Point = Tuple[int, int]


@dataclass
class Route:
    """A planned route through a sequence of waypoints.

    Attributes:
        waypoints: Ordered list of (x, y) points the rider passes through.
        estimated_ticks: Estimated number of ticks required to traverse the
            route at the rider's speed.
    """

    waypoints: List[Point]
    estimated_ticks: int


class PathPlanner:
    """Plans right-angle, street-following paths on the grid map.

    Attributes:
        cell_size: Size of one grid cell in units.
        map_size: Size of the whole map in units.
    """

    def __init__(self, cell_size: int = CELL_SIZE, map_size: int = MAP_SIZE) -> None:
        """Create a path planner.

        Args:
            cell_size: Size of one grid cell in units.
            map_size: Size of the whole map in units.
        """
        self.cell_size = cell_size
        self.map_size = map_size

    def snap(self, value: int) -> int:
        """Snap a coordinate to the nearest street line inside the map.

        Args:
            value: Coordinate to snap.

        Returns:
            The nearest multiple of the cell size within [0, map_size].
        """
        snapped = int(round(value / self.cell_size)) * self.cell_size
        return max(0, min(self.map_size, snapped))

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street line.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def _advance(value: int, target: int, speed: int) -> int:
        """Move a scalar coordinate toward a target by at most ``speed``."""
        step = min(speed, abs(target - value))
        if target > value:
            return value + step
        return value - step

    def next_step(self, x: int, y: int, tx: int, ty: int, speed: int) -> Tuple[int, int, bool]:
        """Compute the position after one tick of movement toward a target.

        Movement rules:
          * If the rider is on a horizontal street (y on a grid line) and the
            target is not in the same column, it moves horizontally first.
          * Otherwise, if the rider is on a vertical street (x on a grid line)
            and the target is not in the same row, it moves vertically.
          * If the target is directly above or below the rider, the special
            case flag is set.
          * If the rider is off every street (for example after an error),
            it is snapped onto the nearest vertical street.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            speed: Maximum distance moved in one tick.

        Returns:
            A tuple ``(new_x, new_y, special_case)``.
        """
        step_limit = max(1, int(speed))
        if (x, y) == (tx, ty):
            return x, y, False

        if x != tx and y % self.cell_size == 0:
            return self._advance(x, tx, step_limit), y, False

        if y != ty and x % self.cell_size == 0:
            new_y = self._advance(y, ty, step_limit)
            return x, new_y, x == tx

        # Recovery: the rider is off the street network.
        return self.snap(x), y, False

    def _corner_path(self, a: Point, b: Point) -> List[Point]:
        """Return the intermediate waypoints for a right-angle path from a to b.

        The path follows the same priority as ``next_step``: horizontal first
        when the start point lies on a horizontal street, otherwise vertical.
        """
        if a == b:
            return []
        if a[1] % self.cell_size == 0:
            corner = (b[0], a[1])
        else:
            corner = (a[0], b[1])
        points: List[Point] = []
        if corner != a and corner != b:
            points.append(corner)
        points.append(b)
        return points

    def plan_route(self, points: List[Point], speed: int = 10) -> Route:
        """Plan a continuous multi-destination route.

        Args:
            points: Ordered list of points, starting with the rider's current
                position, followed by each destination (restaurant, customer).
            speed: Rider speed in units per tick, used for the time estimate.

        Returns:
            A Route with all waypoints and an estimated tick count.

        Raises:
            ValueError: If no points are supplied or the speed is not positive.
        """
        if not points:
            raise ValueError("At least one point is required to plan a route.")
        if speed <= 0:
            raise ValueError("Speed must be positive.")

        waypoints: List[Point] = [(int(points[0][0]), int(points[0][1]))]
        total_length = 0
        for target in points[1:]:
            dest = (int(target[0]), int(target[1]))
            for wp in self._corner_path(waypoints[-1], dest):
                total_length += self.manhattan(waypoints[-1], wp)
                waypoints.append(wp)
        estimated_ticks = -(-total_length // speed)
        return Route(waypoints=waypoints, estimated_ticks=estimated_ticks)

    def estimate_ticks(self, start: Point, target: Point, speed: int) -> int:
        """Estimate the ticks needed to travel between two points along streets."""
        if speed <= 0:
            raise ValueError("Speed must be positive.")
        return -(-self.manhattan(start, target) // speed)
