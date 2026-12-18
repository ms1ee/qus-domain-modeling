"""Grid-based path planning for the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Grid lines (coordinates divisible
by 100) are streets. Restaurants and customers sit on intersections. Routes
are built from axis-aligned segments that lie on streets, so every route
follows streets and uses right-angle turns only.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

CELL_SIZE = 100
GRID_DIM = 8
MAP_SIZE = CELL_SIZE * GRID_DIM


@dataclass(frozen=True)
class Coordinate:
    """An integer point on the map.

    Attributes:
        x: Horizontal coordinate.
        y: Vertical coordinate.
    """

    x: int
    y: int

    def as_tuple(self) -> Tuple[int, int]:
        """Return the point as an ``(x, y)`` tuple."""
        return (self.x, self.y)


@dataclass(frozen=True)
class GridCell:
    """Description of one cell of the grid map.

    Attributes:
        grid_x: Column index of the cell.
        grid_y: Row index of the cell.
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
        is_street: Whether the cell's top-left corner lies on a street.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool


class GridMap:
    """Square grid map with streets on every multiple of the cell size."""

    def __init__(self, cell_size: int = CELL_SIZE,
                 grid_dim: int = GRID_DIM) -> None:
        """Create a grid map.

        Args:
            cell_size: Side length of one cell in units.
            grid_dim: Number of cells per row and column.
        """
        self.cell_size = cell_size
        self.grid_dim = grid_dim
        self.size = cell_size * grid_dim

    def is_within(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map (inclusive)."""
        return 0 <= x <= self.size and 0 <= y <= self.size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a grid intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def snap(self, value: int) -> int:
        """Snap a coordinate to the top-left corner of its grid cell.

        Values are clamped to ``[0, size]`` first so abnormal input never
        produces a point outside the map.

        Args:
            value: Raw coordinate.

        Returns:
            The snapped coordinate, a multiple of the cell size.
        """
        clamped = min(max(int(value), 0), self.size)
        return min((clamped // self.cell_size) * self.cell_size, self.size)

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the grid cell containing the point ``(x, y)``.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            A ``GridCell`` describing the containing cell.
        """
        gx = min(max(int(x) // self.cell_size, 0), self.grid_dim - 1)
        gy = min(max(int(y) // self.cell_size, 0), self.grid_dim - 1)
        center_x = (gx * self.cell_size) + self.cell_size // 2
        center_y = (gy * self.cell_size) + self.cell_size // 2
        return GridCell(
            grid_x=gx,
            grid_y=gy,
            center_x=center_x,
            center_y=center_y,
            is_street=self.is_street(gx * self.cell_size, gy * self.cell_size),
        )

    def cells(self) -> List[GridCell]:
        """Return all cells of the map (``grid_dim ** 2`` items)."""
        return [
            self.cell_at(gx * self.cell_size, gy * self.cell_size)
            for gy in range(self.grid_dim)
            for gx in range(self.grid_dim)
        ]


class PathPlanner:
    """Plans street-following routes between points on the grid map."""

    def __init__(self, grid: GridMap = None) -> None:
        """Create a planner.

        Args:
            grid: Map to plan on. A default 8x8 map is used when omitted.
        """
        self.grid = grid if grid is not None else GridMap()

    def _segment_ok(self, a: Tuple[int, int], b: Tuple[int, int]) -> bool:
        """Return True if the axis-aligned segment a-b lies on a street."""
        if a == b:
            return True
        cell = self.grid.cell_size
        if a[0] == b[0]:
            return a[0] % cell == 0
        if a[1] == b[1]:
            return a[1] % cell == 0
        return False

    @staticmethod
    def _waypoints(start: Tuple[int, int], corner: Tuple[int, int],
                   goal: Tuple[int, int]) -> List[Coordinate]:
        """Build the list of waypoints after ``start``, without duplicates."""
        points: List[Tuple[int, int]] = []
        for point in (corner, goal):
            if point == start:
                continue
            if points and points[-1] == point:
                continue
            points.append(point)
        return [Coordinate(x, y) for x, y in points]

    def plan(self, start: Tuple[int, int],
             goal: Tuple[int, int]) -> List[Coordinate]:
        """Plan a street route from ``start`` to ``goal``.

        Horizontal-first routes are preferred. When the rider is directly
        above or below the target the route is a single straight segment
        (special case handled by the same logic).

        Args:
            start: Current position on a street.
            goal: Target position on a street.

        Returns:
            Waypoints after ``start`` ending at ``goal``. Empty when the two
            points are equal.

        Raises:
            ValueError: If a point is off the map, off the streets, or no
                street-based route exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        for label, point in (("start", start), ("goal", goal)):
            if not self.grid.is_within(*point):
                raise ValueError(f"{label} {point} is outside the map")
            if not self.grid.is_street(*point):
                raise ValueError(f"{label} {point} is not on a street")
        if start == goal:
            return []
        corners = ((goal[0], start[1]), (start[0], goal[1]))
        for corner in corners:
            if self._segment_ok(start, corner) and self._segment_ok(corner, goal):
                return self._waypoints(start, corner, goal)
        raise ValueError(f"no street route from {start} to {goal}")

    def plan_route(self, start: Tuple[int, int],
                   stops: Sequence[Tuple[int, int]]) -> List[Coordinate]:
        """Plan a continuous route through several stops in order.

        Used for the restaurant-then-customer route of an order.

        Args:
            start: Starting position.
            stops: Ordered destinations.

        Returns:
            Concatenated waypoints for every leg of the route.
        """
        route: List[Coordinate] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            route.extend(self.plan(current, target))
            current = target
        return route


def path_length(start: Tuple[int, int], waypoints: Sequence[Coordinate]) -> int:
    """Return the total travelled distance along ``waypoints``.

    Args:
        start: Starting point.
        waypoints: Ordered waypoints; consecutive points are axis-aligned.

    Returns:
        Sum of Manhattan distances between consecutive points.
    """
    total = 0
    current = start
    for point in waypoints:
        total += abs(point.x - current[0]) + abs(point.y - current[1])
        current = (point.x, point.y)
    return total
