"""Grid-based path planning for the 800x800 food delivery map.

The map is an 8x8 grid of 100x100 cells. Streets are the grid lines whose
x or y coordinate is a multiple of 100. Restaurants and customers sit at
cell centres (coordinates such as 50, 150, ...), which are not on streets;
the planner therefore routes a vehicle to a street access point next to the
destination cell and then makes a short final approach into the cell.

All generated paths consist of axis-aligned segments only, so movement is
always horizontal or vertical (right-angle turns between segments).
"""

import logging
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class PathPlanner:
    """Plans axis-aligned routes on the street grid.

    Attributes:
        grid_size: Number of cells along one axis (8).
        cell_size: Side length of one cell in map units (100).
        map_size: Total map side length (grid_size * cell_size).
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells per axis. Must be positive.
            cell_size: Cell side length in map units. Must be positive.

        Raises:
            ValueError: If either argument is not positive.
        """
        if grid_size <= 0 or cell_size <= 0:
            raise ValueError("grid_size and cell_size must be positive.")
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def clamp(self, value: int) -> int:
        """Clamp a coordinate into the map range ``[0, map_size]``."""
        return max(0, min(self.map_size, int(value)))

    def cell_index(self, value: int) -> int:
        """Return the grid index (0..grid_size-1) containing a coordinate.

        Values outside the map are clamped to the nearest edge cell.
        """
        return min(max(int(value), 0) // self.cell_size, self.grid_size - 1)

    def cell_center(self, value: int) -> int:
        """Return the centre coordinate of the cell containing ``value``.

        Implements ``center = (value // 100) * 100 + 50`` with clamping so
        that the map edge (800) maps to the last cell centre (750).
        """
        return self.cell_index(value) * self.cell_size + self.cell_size // 2

    def to_cell_center(self, point: Sequence[int]) -> Point:
        """Convert a raw ``(x, y)`` input into the centre of its grid cell."""
        return (self.cell_center(point[0]), self.cell_center(point[1]))

    def is_road(self, x: int, y: int) -> bool:
        """Return True if ``(x, y)`` lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def road_nodes(self) -> List[Point]:
        """Return all street intersections of the map, in row-major order."""
        step = self.cell_size
        return [
            (i * step, j * step)
            for j in range(self.grid_size + 1)
            for i in range(self.grid_size + 1)
        ]

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def access_points(self, goal: Sequence[int]) -> List[Point]:
        """Return the street points adjacent to the cell containing ``goal``.

        Each cell has four bounding streets; the returned points are the
        points on those streets that are aligned with the goal.
        """
        gx, gy = int(goal[0]), int(goal[1])
        left = self.cell_index(gx) * self.cell_size
        bottom = self.cell_index(gy) * self.cell_size
        candidates = [
            (left, gy),
            (left + self.cell_size, gy),
            (gx, bottom),
            (gx, bottom + self.cell_size),
        ]
        return [(self.clamp(x), self.clamp(y)) for x, y in candidates]

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan an axis-aligned route from ``start`` to ``goal``.

        The route first reaches the cheapest street access point of the goal
        cell using an L-shaped path that prefers running along streets, then
        makes the final straight approach into the goal.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``, normally a cell centre.

        Returns:
            A list of waypoints (excluding ``start``) ending at ``goal``.
            An empty list means ``start`` already equals ``goal``.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        if start_pt == goal_pt:
            return []

        access = min(
            self.access_points(goal_pt),
            key=lambda p: (self.manhattan(start_pt, p), p),
        )
        sx, sy = start_pt
        ax, ay = access
        # Route A: horizontal along y=sy, then vertical along x=ax.
        # Route B: vertical along x=sx, then horizontal along y=ay.
        # Prefer the route whose first leg runs along a street.
        if sy % self.cell_size == 0 or sx % self.cell_size != 0:
            corner = (ax, sy)
        else:
            corner = (sx, ay)

        raw = [corner, access, goal_pt]
        return self._dedupe(raw, start_pt)

    @staticmethod
    def _dedupe(points: List[Point], start: Point) -> List[Point]:
        """Remove consecutive duplicate points, including the start point."""
        result: List[Point] = []
        prev = start
        for point in points:
            if point != prev:
                result.append(point)
                prev = point
        return result

    def route_length(self, start: Sequence[int], points: Sequence[Point]) -> int:
        """Return the total travelled length of a waypoint list from ``start``."""
        total = 0
        prev = (int(start[0]), int(start[1]))
        for point in points:
            total += self.manhattan(prev, point)
            prev = point
        return total
