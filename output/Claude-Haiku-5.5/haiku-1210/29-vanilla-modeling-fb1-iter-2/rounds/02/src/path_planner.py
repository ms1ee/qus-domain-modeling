"""Grid-based path planning for rider navigation.

The map is an 800x800 unit plane divided into an 8x8 grid of 100x100 cells.
Streets run along grid lines (coordinates that are multiples of the cell
size). The planner prefers Manhattan routes that travel along streets and
produces axis-aligned segments only, so riders make right-angle turns.
"""
from __future__ import annotations

from typing import List, Tuple

Point = Tuple[int, int]


class PathPlanner:
    """Plan and execute axis-aligned routes on the grid.

    Attributes:
        grid_size: Number of cells per row/column (8).
        cell_size: Width/height of one cell in map units (100).
        map_size: Total map width/height in units (800).
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells along each axis.
            cell_size: Size of each cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_street_point(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def cell_center(self, coord: int) -> int:
        """Convert one coordinate to the center of its grid cell.

        Uses ``center = (coord // cell_size) * cell_size + cell_size // 2``
        with the index clamped to the valid grid range, so that boundary
        values such as 800 map to the last cell.

        Args:
            coord: Raw coordinate (0-800).

        Returns:
            Center coordinate of the containing cell.
        """
        index = min(max(coord // self.cell_size, 0), self.grid_size - 1)
        return index * self.cell_size + self.cell_size // 2

    def plan_route(self, start: Point, goal: Point) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        If the two points share an axis, a straight route is returned
        (special case: directly above/below or beside the target). Otherwise
        a single right-angle corner is chosen; the corner that keeps more
        segments on streets is preferred.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            List of waypoints ending with ``goal``. Empty if already there.
        """
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [goal]
        cs = self.cell_size
        score_horizontal_first = int(sy % cs == 0) + int(gx % cs == 0)
        score_vertical_first = int(sx % cs == 0) + int(gy % cs == 0)
        if score_vertical_first > score_horizontal_first:
            corner = (sx, gy)
        else:
            corner = (gx, sy)
        return [corner, goal]

    def step(self, pos: Point, route: List[Point], speed: int) -> Tuple[Point, List[Point]]:
        """Advance a position along a route by up to ``speed`` units.

        This is a pure function: the inputs are not modified.

        Args:
            pos: Current position.
            route: Remaining waypoints (last one is the goal).
            speed: Maximum distance to move this tick.

        Returns:
            Tuple of (new position, remaining waypoints).
        """
        x, y = pos
        remaining = list(route)
        budget = speed
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dx = tx - x
            dy = ty - y
            if dx == 0 and dy == 0:
                remaining.pop(0)
                continue
            if dx != 0:
                moved = min(budget, abs(dx))
                x += moved if dx > 0 else -moved
                budget -= moved
            if dy != 0 and budget > 0:
                moved = min(budget, abs(dy))
                y += moved if dy > 0 else -moved
                budget -= moved
            if (x, y) == (tx, ty):
                remaining.pop(0)
        return (x, y), remaining
