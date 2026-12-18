"""Grid-based path planning for riders.

The map is an 8x8 grid of 100x100 cells. Streets are the grid lines, i.e.
points whose x or y coordinate is a multiple of the cell size. Riders always
move along streets using straight segments and right-angle turns.
"""

from typing import List, Sequence, Tuple

GRID_SIZE = 8
CELL_SIZE = 100


class PathPlanner:
    """Pathfinding helper that moves riders along the street grid."""

    def __init__(self, grid_size: int = GRID_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells along one side of the map.
            cell_size: Size of one cell in coordinate units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size

    @property
    def map_size(self) -> int:
        """Return the total map side length in coordinate units."""
        return self.grid_size * self.cell_size

    def snap_to_grid(self, value: int) -> int:
        """Snap a raw coordinate to the top-left corner of its grid cell.

        Args:
            value: Raw coordinate in the range 0..map_size.

        Returns:
            The snapped coordinate, clamped to the map boundaries.
        """
        snapped = (int(value) // self.cell_size) * self.cell_size
        return max(0, min(snapped, self.map_size))

    def is_street_point(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a grid intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def step(self, x: int, y: int, tx: int, ty: int,
             budget: int) -> Tuple[int, int, int]:
        """Advance from (x, y) towards (tx, ty) by at most ``budget`` units.

        Movement prefers the street the rider is currently on: when the rider
        is on a horizontal street it first travels horizontally, otherwise it
        travels vertically along the vertical street it is on. This keeps the
        rider on streets at every point of the trip.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            budget: Maximum number of units to travel in this call.

        Returns:
            A tuple ``(new_x, new_y, used_units)``.
        """
        moved = 0
        budget = int(budget)
        while budget > 0 and (x, y) != (tx, ty):
            if x != tx and (y % self.cell_size == 0 or y == ty):
                delta = min(budget, abs(tx - x))
                x += delta if tx > x else -delta
            elif y != ty:
                delta = min(budget, abs(ty - y))
                y += delta if ty > y else -delta
            else:
                delta = min(budget, abs(tx - x))
                x += delta if tx > x else -delta
            budget -= delta
            moved += delta
        return x, y, moved

    def trace_route(self, start: Tuple[int, int],
                    waypoints: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """Build the unit-step route from ``start`` through all waypoints.

        Args:
            start: Starting point (x, y).
            waypoints: Ordered destinations, e.g. restaurant then customer.

        Returns:
            List of visited points including the starting point.
        """
        points = [tuple(start)]
        x, y = start
        for tx, ty in waypoints:
            while (x, y) != (tx, ty):
                x, y, moved = self.step(x, y, tx, ty, 1)
                if moved == 0:
                    break
                points.append((x, y))
        return points
