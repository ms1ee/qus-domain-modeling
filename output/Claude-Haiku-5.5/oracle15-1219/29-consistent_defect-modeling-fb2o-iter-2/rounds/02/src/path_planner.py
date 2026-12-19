"""Grid-based path planning for riders.

Riders only move along streets. A street is any grid line, i.e. a point whose
x or y coordinate is a multiple of CELL_SIZE. Movement is axis-aligned, so
right-angle turns happen at intersections. Restaurant and customer locations
are always placed on intersections, which guarantees that every computed
step stays on the road network.
"""

from typing import Tuple

import config


class PathPlanner:
    """Computes street-following movement steps for riders.

    Attributes:
        grid_size: Number of cells per side of the map (8).
    """

    def __init__(self) -> None:
        """Create a planner for the configured grid."""
        self.grid_size = config.GRID_CELLS

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0

    @staticmethod
    def is_on_horizontal_street(y: int) -> bool:
        """Return True if the y coordinate lies on a horizontal street."""
        return y % config.CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_directly_above_or_below(x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the rider is vertically aligned with the target.

        This is the special case where the rider moves straight up or down
        toward the destination without any horizontal component.
        """
        return x == tx and y != ty

    def next_segment(
        self, x: int, y: int, tx: int, ty: int, max_dist: int
    ) -> Tuple[int, int, int]:
        """Compute the next axis-aligned movement toward a target.

        Priority rules:
        1. If the rider is on a horizontal street (or already on the target's
           row) and is not yet on the target's column, move horizontally.
        2. Otherwise move vertically toward the target row.
        3. Fall back to horizontal movement if nothing else applies.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            max_dist: Maximum distance that may be covered in this call.

        Returns:
            A tuple ``(new_x, new_y, distance_used)``. ``distance_used`` is 0
            when the rider is already at the target or ``max_dist`` is not
            positive.
        """
        if (x, y) == (tx, ty) or max_dist <= 0:
            return x, y, 0

        if x != tx and (self.is_on_horizontal_street(y) or y == ty):
            axis = "x"
        elif y != ty:
            axis = "y"
        else:
            axis = "x"

        if axis == "x":
            diff = tx - x
            step = min(max_dist, abs(diff)) * (1 if diff > 0 else -1)
            return x + step, y, abs(step)

        diff = ty - y
        step = min(max_dist, abs(diff)) * (1 if diff > 0 else -1)
        return x, y + step, abs(step)
