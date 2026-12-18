"""Grid-based path planning for riders.

The map is an 8x8 grid of 100x100 cells (800x800 units). Roads are the grid
lines, i.e. every point whose x or y coordinate is a multiple of 100.
Riders always move along these lines, using straight segments and right-angle
turns.
"""

from typing import List, Sequence, Tuple

GRID_SIZE = 8
CELL_SIZE = 100

Point = Tuple[int, int]


class PathPlanner:
    """Computes single-tick movement steps and full routes on the street grid."""

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells along each axis.
            cell_size: Edge length of one cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_valid_point(self, x: int, y: int) -> bool:
        """Return True if ``(x, y)`` lies inside the map bounds."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if ``(x, y)`` lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    @staticmethod
    def _advance(current: int, target: int, step: int) -> int:
        """Move ``current`` toward ``target`` by at most ``step`` without overshooting."""
        if current < target:
            return min(current + step, target)
        if current > target:
            return max(current - step, target)
        return current

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Tuple[int, int, bool]:
        """Compute the position after one tick of movement toward a target.

        Strategy (street-first):
            1. If already at the target, stay put.
            2. If the rider is directly above or below the target (same x),
               travel straight along that column. This is flagged as a
               special case.
            3. Otherwise, if the rider is on a horizontal street, travel
               horizontally toward the target column.
            4. Fallback: travel vertically toward the target row.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            Tuple ``(new_x, new_y, special_case)``.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if (x, y) == (tx, ty):
            return x, y, False
        if x == tx:
            return x, self._advance(y, ty, speed), True
        if y % self.cell_size == 0:
            return self._advance(x, tx, speed), y, False
        return x, self._advance(y, ty, speed), False

    def trace_route(self, x: int, y: int, targets: Sequence[Point],
                    speed: int, max_steps: int = 2000) -> List[Point]:
        """Compute the sequence of positions visited while visiting ``targets`` in order.

        This supports multi-destination planning (rider location -> restaurant
        -> customer). The result is used for route visualisation and for
        estimating travel time.

        Args:
            x: Starting x coordinate.
            y: Starting y coordinate.
            targets: Ordered list of ``(x, y)`` destinations.
            speed: Units moved per tick.
            max_steps: Safety limit on the number of steps per leg.

        Returns:
            List of points starting with the start position. The number of
            ticks needed equals ``len(result) - 1``.
        """
        points: List[Point] = [(x, y)]
        for tx, ty in targets:
            steps = 0
            while (x, y) != (tx, ty):
                x, y, _ = self.next_position(x, y, tx, ty, speed)
                points.append((x, y))
                steps += 1
                if steps > max_steps:
                    break
        return points
