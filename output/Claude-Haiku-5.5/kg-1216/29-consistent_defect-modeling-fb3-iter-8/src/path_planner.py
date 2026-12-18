"""Grid-based path planning for riders on the 800x800 street map.

Streets are the grid lines where an x or y coordinate is a multiple of the
cell size (100 units).  Riders always move along streets using right-angle
turns and straight-line runs.  Restaurant and customer locations sit on
intersections, so every planned route stays on the street network.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class Grid:
    """Description of the street grid used for pathfinding and display.

    Attributes:
        map_size: Side length of the square map in units (800).
        cell_size: Side length of one grid cell in units (100).
        rows: Number of cell rows (8).
        columns: Number of cell columns (8).
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a grid.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one cell in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.rows = map_size // cell_size
        self.columns = self.rows

    def contains(self, x: int, y: int) -> bool:
        """Return True if the point lies within the map boundaries."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street_row(self, y: int) -> bool:
        """Return True if the horizontal line ``y`` is a street."""
        return y % self.cell_size == 0

    def is_street_col(self, x: int) -> bool:
        """Return True if the vertical line ``x`` is a street."""
        return x % self.cell_size == 0

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point ``(x, y)`` lies on the street network."""
        return self.contains(x, y) and (self.is_street_row(y) or self.is_street_col(x))

    def nearest_street_line(self, value: int) -> int:
        """Return the closest street line coordinate to ``value``."""
        line = int(round(value / self.cell_size)) * self.cell_size
        return min(max(line, 0), self.map_size)

    def cell_of(self, x: int, y: int) -> Tuple[int, int]:
        """Return the ``(row, column)`` of the cell containing ``(x, y)``."""
        row = min(max(y // self.cell_size, 0), self.rows - 1)
        col = min(max(x // self.cell_size, 0), self.columns - 1)
        return row, col

    def cell_center(self, row: int, col: int) -> Point:
        """Return the centre point of the cell at ``(row, col)``."""
        half = self.cell_size // 2
        return col * self.cell_size + half, row * self.cell_size + half


@dataclass
class Route:
    """A planned route made of connected street waypoints.

    Attributes:
        points: Ordered list of waypoints, starting at the rider position.
        total_distance: Total Manhattan length of the route in units.
        estimated_time: Estimated number of ticks needed to travel the route.
    """

    points: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_time: int = 0


class PathPlanner:
    """Computes single-step movements and multi-stop routes on the grid."""

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create a planner bound to ``grid`` (a default 800x800 grid if omitted)."""
        self.grid = grid if grid is not None else Grid()
        self.grid_size = self.grid.rows
        self.cell_size = self.grid.cell_size

    @staticmethod
    def _advance_axis(current: int, target: int, speed: int) -> int:
        """Move ``current`` toward ``target`` by at most ``speed`` units."""
        delta = target - current
        if delta == 0:
            return current
        step = min(abs(delta), speed)
        return current + step if delta > 0 else current - step

    def is_special_move(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True if the rider is directly above or below the target.

        This is the PRD special case: the rider shares the target's column
        and makes a straight vertical run to reach it.
        """
        return (x, y) != (tx, ty) and x == tx

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Tuple[int, int]:
        """Compute the position reached after one tick of movement.

        Movement priority:
          1. If aligned with the target column (directly above or below it),
             run straight vertically.
          2. If aligned with the target row, run straight horizontally.
          3. If on a horizontal street, travel horizontally first.
          4. Otherwise travel vertically along the current vertical street.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            The new ``(x, y)`` position after one tick.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if (x, y) == (tx, ty):
            return x, y
        if x == tx:
            return x, self._advance_axis(y, ty, speed)
        if y == ty:
            return self._advance_axis(x, tx, speed), y
        if self.grid.is_street_row(y):
            return self._advance_axis(x, tx, speed), y
        if self.grid.is_street_col(x):
            return x, self._advance_axis(y, ty, speed)
        nearest = self.grid.nearest_street_line(y)
        return x, self._advance_axis(y, nearest, speed)

    def _leg(self, start: Point, end: Point) -> List[Point]:
        """Return the waypoints needed to go from ``start`` to ``end`` on streets."""
        if start[0] == end[0] or start[1] == end[1]:
            return [end]
        if self.grid.is_street_row(start[1]):
            corner = (end[0], start[1])
        else:
            corner = (start[0], end[1])
        return [corner, end]

    def plan_route(self, start: Point, stops: Sequence[Point], speed: int) -> Route:
        """Plan a route visiting ``stops`` in the given order.

        The stop order is preserved so that the pickup is always completed
        before the delivery.

        Args:
            start: Starting point (the rider's current position).
            stops: Ordered destinations, e.g. ``[restaurant, customer]``.
            speed: Rider speed in units per tick.

        Returns:
            A :class:`Route` describing the waypoints, length and duration.
        """
        current: Point = (int(start[0]), int(start[1]))
        points: List[Point] = [current]
        for stop in stops:
            destination: Point = (int(stop[0]), int(stop[1]))
            points.extend(self._leg(current, destination))
            current = destination

        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        estimated = math.ceil(total / speed) if speed > 0 else 0
        logger.debug("Planned route with %d waypoints, length %d", len(points), total)
        return Route(points=points, total_distance=float(total), estimated_time=estimated)
