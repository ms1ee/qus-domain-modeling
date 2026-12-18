"""Grid-based path planning for riders.

Riders always move along streets. The planner uses a deterministic
"horizontal first, then vertical" rule that keeps every position on a
street at all times, and handles riders that are part-way along a block
(for example after receiving a new order mid-street).
"""

import math

from grid_map import GridMap


class PathPlanner:
    """Computes the next position of a rider on the street grid."""

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map: Optional :class:`GridMap`; a default one is created
                when omitted.
        """
        self.grid_map = grid_map or GridMap()
        self.grid_size = self.grid_map.grid_dimension

    @staticmethod
    def _step(current, target, speed):
        """Move ``current`` toward ``target`` by at most ``speed`` units."""
        if current == target:
            return current
        step = min(speed, abs(target - current))
        return current + step if target > current else current - step

    def _next_street_toward(self, value, target):
        """Return the nearest street line on the way from ``value`` to ``target``."""
        cell = self.grid_map.cell_size
        if target > value:
            return (value // cell + 1) * cell
        return (value // cell) * cell

    def next_position(self, x, y, tx, ty, speed):
        """Compute the position after one tick of movement toward a target.

        Movement rules:
            * If y lies on a street row, move horizontally toward ``tx``.
            * Once aligned with ``tx``, move vertically toward ``ty``.
            * If the rider is mid-block on a vertical street, continue
              vertically (or snap to the next street line when it must
              turn horizontally).

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick (units).

        Returns:
            Tuple ``(new_x, new_y)``.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        cell = self.grid_map.cell_size
        if (x, y) == (tx, ty):
            return x, y
        if y % cell != 0:
            # Mid-block on a vertical street: x is a street line.
            if x == tx:
                return x, self._step(y, ty, speed)
            boundary = self._next_street_toward(y, ty)
            return x, self._step(y, boundary, speed)
        if x != tx:
            return self._step(x, tx, speed), y
        return x, self._step(y, ty, speed)

    @staticmethod
    def is_directly_aligned(x, y, tx, ty):
        """Return True when the rider is directly above or below the target.

        This is the "special case" in which the rider only needs vertical
        movement to reach the target.
        """
        return x == tx and y != ty

    @staticmethod
    def manhattan_distance(x1, y1, x2, y2):
        """Return the Manhattan distance between two points."""
        return abs(x1 - x2) + abs(y1 - y2)

    @staticmethod
    def euclidean_distance(x1, y1, x2, y2):
        """Return the Euclidean distance between two points."""
        return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)

    def estimate_ticks(self, x, y, tx, ty, speed):
        """Estimate the number of ticks needed to reach a target along streets."""
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(self.manhattan_distance(x, y, tx, ty) / speed)
