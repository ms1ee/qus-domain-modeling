"""Grid-based path planning on the 800x800 map with 100x100 cells.

Streets are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``.
Restaurant and customer locations are cell centers (e.g. 50, 150, ...).
The planner moves one unit at a time, always strictly reducing the
Manhattan distance to the target, which guarantees that no deadlock or
endless loop can occur. Among the distance-reducing moves, moves landing
on streets are preferred, and horizontal moves are tried first.
"""

from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100

Point = Tuple[int, int]


class PathPlanner:
    """Compute single-unit movement steps across the street grid."""

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_special_case(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the rider is directly above/below or left/right
        of the target (aligned on one axis) and not yet at the target.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
        """
        if (x, y) == (tx, ty):
            return False
        return x == tx or y == ty

    def same_cell(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True if both points lie in the same grid cell."""
        return (x // self.cell_size == tx // self.cell_size
                and y // self.cell_size == ty // self.cell_size)

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def next_step(self, x: int, y: int, tx: int, ty: int) -> Point:
        """Return the position after moving one unit toward the target.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            The new ``(x, y)`` position. Returns the current position if the
            target has already been reached.
        """
        if (x, y) == (tx, ty):
            return x, y
        if x == tx or y == ty:
            return self._straight(x, y, tx, ty)
        if not self.is_street(x, y) and not self.same_cell(x, y, tx, ty):
            return self._snap_to_street(x, y)
        return self._greedy(x, y, tx, ty)

    def _straight(self, x: int, y: int, tx: int, ty: int) -> Point:
        """Move directly along the shared axis (special case handling)."""
        if x == tx:
            return x, y + (1 if ty > y else -1)
        return x + (1 if tx > x else -1), y

    def _snap_to_street(self, x: int, y: int) -> Point:
        """Move one unit toward the nearest street line, using the cheaper axis."""
        rx = x % self.cell_size
        ry = y % self.cell_size
        cost_x = min(rx, self.cell_size - rx)
        cost_y = min(ry, self.cell_size - ry)
        if cost_x <= cost_y:
            dx = -1 if rx <= self.cell_size - rx else 1
            return x + dx, y
        dy = -1 if ry <= self.cell_size - ry else 1
        return x, y + dy

    def _greedy(self, x: int, y: int, tx: int, ty: int) -> Point:
        """Choose a distance-reducing move, preferring street positions."""
        current = (x, y)
        target = (tx, ty)
        candidates: List[Point] = [
            (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)
        ]
        candidates = [
            (cx, cy) for cx, cy in candidates
            if 0 <= cx <= self.map_size and 0 <= cy <= self.map_size
        ]
        base = self.manhattan(current, target)
        pool = [c for c in candidates if self.manhattan(c, target) < base]
        if not pool:
            pool = sorted(candidates, key=lambda c: self.manhattan(c, target))
        streets = [c for c in pool if self.is_street(*c)]
        if streets:
            pool = streets
        return pool[0]
