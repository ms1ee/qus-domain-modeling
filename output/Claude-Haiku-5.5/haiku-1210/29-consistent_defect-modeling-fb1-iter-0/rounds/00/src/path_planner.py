"""Grid-based path planning on the 800x800 street map.

Streets are the grid lines where an x or y coordinate is a multiple of the
cell size. Riders always travel along streets, using straight segments and
right-angle turns.
"""

import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

from config import param

Point = Tuple[int, int]


class GridMap:
    """Geometry of the square street grid.

    Attributes:
        map_size: Side length of the map in units.
        cell_size: Side length of one grid cell in units.
        rows: Number of cell rows.
        columns: Number of cell columns.
    """

    def __init__(self, map_size: int, cell_size: int) -> None:
        """Create the grid geometry.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one cell in units.

        Raises:
            ValueError: If the geometry is inconsistent.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size:
            raise ValueError("invalid map geometry")
        self.map_size = map_size
        self.cell_size = cell_size
        self.rows = map_size // cell_size
        self.columns = map_size // cell_size

    def in_bounds(self, point: Point) -> bool:
        """Return True if ``point`` lies on the map."""
        x, y = point
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def cell_of(self, point: Point) -> Tuple[int, int]:
        """Return the ``(row, column)`` of the cell containing ``point``."""
        x, y = point
        row = min(y // self.cell_size, self.rows - 1)
        col = min(x // self.cell_size, self.columns - 1)
        return row, col


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered list of points the rider passes through.
        total_time: Estimated travel time in ticks.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_time: int = 0


class PathPlanner:
    """Computes street-following paths and single-tick movement steps."""

    def __init__(self) -> None:
        """Create a planner for the configured map geometry."""
        self.grid = GridMap(int(param("map_size")), int(param("cell_size")))
        self.grid_size = self.grid.rows

    def plan_segment(self, start: Point, goal: Point) -> List[Point]:
        """Plan a street-following path from ``start`` to ``goal``.

        The path is straight when the points share a row or column. Otherwise
        it is an L-shape whose corner lies on a street: the rider moves along
        its current street first, so the path never leaves the streets.

        Args:
            start: Current position (must lie on a street).
            goal: Destination (must lie on a street).

        Returns:
            Waypoints after ``start``, ending with ``goal``.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [goal]
        cell = self.grid.cell_size
        if sy % cell == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        return [corner, goal]

    def plan_route(
        self, start: Point, stops: Sequence[Point], speed: int
    ) -> Route:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g., restaurant then customer).
            speed: Movement speed in units per tick.

        Returns:
            A ``Route`` with all waypoints and the estimated tick count.
        """
        waypoints: List[Point] = []
        current = start
        distance = 0
        for stop in stops:
            waypoints.extend(self.plan_segment(current, stop))
            distance += abs(stop[0] - current[0]) + abs(stop[1] - current[1])
            current = stop
        ticks = math.ceil(distance / max(speed, 1))
        return Route(waypoints=waypoints, total_time=ticks)

    def step(self, position: Point, goal: Point, speed: int) -> Point:
        """Advance up to ``speed`` units along the street path to ``goal``.

        Horizontal movement is preferred while the current row is a street,
        which yields a deterministic right-angle path. Riders never block one
        another, so no lock-based deadlock can occur.

        Args:
            position: Current position.
            goal: Target position.
            speed: Maximum Manhattan distance to travel this tick.

        Returns:
            The new position.
        """
        x, y = position
        gx, gy = goal
        remaining = max(int(speed), 0)
        cell = self.grid.cell_size
        while remaining > 0 and (x, y) != (gx, gy):
            if y % cell == 0 and x != gx:
                delta = min(remaining, abs(gx - x))
                x += delta if gx > x else -delta
                remaining -= delta
            elif y != gy:
                delta = min(remaining, abs(gy - y))
                y += delta if gy > y else -delta
                remaining -= delta
            else:
                break
        return x, y
