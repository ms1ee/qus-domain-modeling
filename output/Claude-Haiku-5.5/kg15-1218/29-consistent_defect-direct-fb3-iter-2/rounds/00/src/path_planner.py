"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 100x100 unit cells. Streets are the grid lines
where the x or y coordinate is a multiple of 100. Riders always travel
along streets, using right-angle turns and straight-line movement.
"""

import math

MAP_SIZE = 800
GRID_CELL = 100
CELL_HALF = GRID_CELL // 2


class PathPlanner:
    """Pathfinding helpers for rider movement on the street grid."""

    @staticmethod
    def to_grid_corner(value):
        """Convert a raw coordinate to the top-left corner of its grid cell.

        Args:
            value: Raw coordinate in the range 0-800.

        Returns:
            Integer multiple of 100 within 0-800.
        """
        clamped = max(0, min(MAP_SIZE, int(value)))
        return (clamped // GRID_CELL) * GRID_CELL

    @staticmethod
    def cell_center(corner):
        """Return the center coordinate of the cell whose corner is given.

        Args:
            corner: Integer coordinate of the cell's top-left corner.

        Returns:
            ``(corner // 100) * 100 + 50``.
        """
        return (corner // GRID_CELL) * GRID_CELL + CELL_HALF

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % GRID_CELL == 0 or y % GRID_CELL == 0

    @staticmethod
    def is_intersection(x, y):
        """Return True if the point is a street crossing."""
        return x % GRID_CELL == 0 and y % GRID_CELL == 0

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two ``(x, y)`` points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def euclidean(a, b):
        """Return the Euclidean distance between two ``(x, y)`` points."""
        return math.hypot(a[0] - b[0], a[1] - b[1])

    @staticmethod
    def nearest_index(origin, points):
        """Return the index of the point closest to ``origin`` (Manhattan).

        Used for multi-destination ordering: the rider greedily visits the
        nearest pending restaurant first, which shortens the total route.

        Args:
            origin: ``(x, y)`` starting point.
            points: Non-empty sequence of ``(x, y)`` points.

        Returns:
            Index into ``points``.
        """
        best_index = 0
        best_distance = None
        for index, point in enumerate(points):
            distance = PathPlanner.manhattan(origin, point)
            if best_distance is None or distance < best_distance:
                best_index = index
                best_distance = distance
        return best_index

    @staticmethod
    def _advance(current, target, step):
        """Move a single coordinate toward ``target`` by at most ``step``."""
        if current == target:
            return current
        delta = min(step, abs(target - current))
        return current + delta if target > current else current - delta

    @classmethod
    def next_position(cls, x, y, tx, ty, speed):
        """Compute the position after one tick of movement toward a target.

        Movement rules:
            * Horizontal movement happens only while the rider is on a
              horizontal street (``y`` multiple of 100).
            * When the rider is directly above or below the target
              (``x == tx``), it moves vertically along that column.
            * If the rider is off a street, it first returns to the nearest
              horizontal street row.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            ``(new_x, new_y)`` tuple.
        """
        step = max(1, int(speed))
        if x == tx and y == ty:
            return x, y
        if x != tx and y % GRID_CELL != 0:
            # Off-street: return to the nearest horizontal street first.
            snapped_y = round(y / GRID_CELL) * GRID_CELL
            return x, cls._advance(y, snapped_y, step)
        if x != tx:
            return cls._advance(x, tx, step), y
        # Directly above or below the target (special case).
        return x, cls._advance(y, ty, step)
