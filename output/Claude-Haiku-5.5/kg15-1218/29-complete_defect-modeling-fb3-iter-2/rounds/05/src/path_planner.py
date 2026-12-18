"""Grid model and grid-based path planning.

The map is an 8x8 grid of 100x100 unit cells (800x800 units). Routes prefer
streets, i.e. horizontal lines y % 100 == 0 and vertical lines x % 100 == 0.
Movement is axis-aligned with right-angle turns.
"""

from typing import List, Optional, Sequence, Tuple

Point = Tuple[int, int]


class Grid:
    """Rectangular grid of square cells.

    Attributes:
        width: Number of cell columns.
        height: Number of cell rows.
        cell_size: Edge length of one cell in map units.
    """

    def __init__(self, width: int = 8, height: int = 8, cell_size: int = 100) -> None:
        """Create a grid.

        Args:
            width: Number of columns.
            height: Number of rows.
            cell_size: Cell edge length in map units.
        """
        self.width = int(width)
        self.height = int(height)
        self.cell_size = int(cell_size)

    @property
    def map_width(self) -> int:
        """Total map width in units."""
        return self.width * self.cell_size

    @property
    def map_height(self) -> int:
        """Total map height in units."""
        return self.height * self.cell_size

    def cell_of(self, point: Sequence[int]) -> Tuple[int, int]:
        """Return the ``(column, row)`` cell containing ``point``.

        Args:
            point: Map coordinates ``(x, y)``.

        Returns:
            Cell indices clamped to the grid.
        """
        x, y = point
        col = min(max(int(x), 0) // self.cell_size, self.width - 1)
        row = min(max(int(y), 0) // self.cell_size, self.height - 1)
        return col, row

    def cell_center(self, col: int, row: int) -> Point:
        """Return the centre coordinates of cell ``(col, row)``."""
        half = self.cell_size // 2
        return col * self.cell_size + half, row * self.cell_size + half

    def is_horizontal_street(self, y: int) -> bool:
        """True if ``y`` lies on a horizontal grid line (street)."""
        return int(y) % self.cell_size == 0

    def is_vertical_street(self, x: int) -> bool:
        """True if ``x`` lies on a vertical grid line (street)."""
        return int(x) % self.cell_size == 0

    def is_street(self, point: Sequence[int]) -> bool:
        """True if the point lies on any street."""
        return self.is_horizontal_street(point[1]) or self.is_vertical_street(point[0])

    def contains(self, point: Sequence[int]) -> bool:
        """True if the point lies inside the map."""
        x, y = point
        return 0 <= x <= self.map_width and 0 <= y <= self.map_height


class PathPlanner:
    """Computes axis-aligned, street-preferring routes on a :class:`Grid`."""

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create a planner.

        Args:
            grid: Grid to plan on; a default 8x8 grid is used if omitted.
        """
        self.grid = grid or Grid()

    def is_special_case(self, start: Sequence[int], target: Sequence[int]) -> bool:
        """Return True when the target is directly above or below the start.

        "Directly above or below" means the two positions share the same x
        coordinate, so the rider moves in a single vertical line with no turn.

        Args:
            start: Current position.
            target: Destination position.

        Returns:
            True if ``start`` and ``target`` have the same x coordinate.
        """
        return start[0] == target[0]

    def plan(self, start: Sequence[int], target: Sequence[int]) -> List[Point]:
        """Plan waypoints from ``start`` to ``target``.

        Straight-line cases (same x or same y) yield a single waypoint. Otherwise
        a single right-angle corner is produced. When the rider stands on a
        horizontal street it travels along it first; when it stands on a
        vertical street it travels along that first; otherwise it moves
        horizontally first.

        Args:
            start: Current position.
            target: Destination position.

        Returns:
            Ordered list of waypoints ending at ``target`` (empty if already there).
        """
        sx, sy = int(start[0]), int(start[1])
        tx, ty = int(target[0]), int(target[1])
        if (sx, sy) == (tx, ty):
            return []
        if sx == tx or sy == ty:
            return [(tx, ty)]
        if self.grid.is_horizontal_street(sy):
            corner = (tx, sy)
        elif self.grid.is_vertical_street(sx):
            corner = (sx, ty)
        else:
            corner = (tx, sy)
        return [corner, (tx, ty)]

    def route_cells(self, points: Sequence[Sequence[int]]) -> List[Tuple[int, int]]:
        """Convert a sequence of map points into the visited grid cells.

        Consecutive duplicates are removed.

        Args:
            points: Map points (positions over time or waypoints).

        Returns:
            Ordered list of ``(column, row)`` cells.
        """
        cells: List[Tuple[int, int]] = []
        for point in points:
            cell = self.grid.cell_of(point)
            if not cells or cells[-1] != cell:
                cells.append(cell)
        return cells
