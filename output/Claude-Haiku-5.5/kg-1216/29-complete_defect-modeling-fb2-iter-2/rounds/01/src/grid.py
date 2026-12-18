"""Grid coordinate system for the 800x800 delivery map.

The map is divided into an 8x8 grid of 100x100 unit cells. Streets run along
the grid lines (coordinates that are multiples of 100). User-supplied
coordinates are converted to cell centres (50, 150, ..., 750).
"""

from dataclasses import dataclass
from typing import Any

MAP_SIZE = 800
CELL_SIZE = 100
GRID_ROWS = 8
GRID_COLS = 8
CELL_HALF = CELL_SIZE // 2
NODE_STEP = 50  # path-planning lattice resolution


@dataclass(frozen=True)
class GridCell:
    """One cell of the 8x8 grid.

    Attributes:
        row: Row index (0 at the bottom).
        col: Column index (0 at the left).
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
        is_street: Whether the cell lies on a street (always False for block
            interiors; streets are the grid lines themselves).
    """

    row: int
    col: int
    center_x: int
    center_y: int
    is_street: bool = False


class Grid:
    """Partition of the map into 64 :class:`GridCell` objects."""

    def __init__(self, rows: int = GRID_ROWS, cols: int = GRID_COLS,
                 cell_size: int = CELL_SIZE, map_size: int = MAP_SIZE) -> None:
        """Build the grid cells.

        Args:
            rows: Number of rows.
            cols: Number of columns.
            cell_size: Side length of one cell in map units.
            map_size: Side length of the whole map in map units.
        """
        self.rows = rows
        self.cols = cols
        self.cell_size = cell_size
        self.map_size = map_size
        self.cells = [
            GridCell(r, c, c * cell_size + cell_size // 2,
                     r * cell_size + cell_size // 2)
            for r in range(rows) for c in range(cols)
        ]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing point ``(x, y)``.

        Out-of-range values are clamped to the nearest border cell.

        Args:
            x: X coordinate in map units.
            y: Y coordinate in map units.

        Returns:
            The matching :class:`GridCell`.
        """
        col = min(max(int(x) // self.cell_size, 0), self.cols - 1)
        row = min(max(int(y) // self.cell_size, 0), self.rows - 1)
        return self.cells[row * self.cols + col]


def is_valid_coordinate(value: Any) -> bool:
    """Return True if ``value`` is an integer within 0-800 (bools excluded)."""
    return (isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value <= MAP_SIZE)


def cell_index(value: int) -> int:
    """Return the grid index (0-7) of a map coordinate, clamped to the map."""
    return min(max(int(value) // CELL_SIZE, 0), GRID_COLS - 1)


def to_cell_center(value: int) -> int:
    """Convert a map coordinate to its cell centre.

    Implements ``center = (grid // 100) * 100 + 50`` with clamping so that
    the boundary value 800 maps to the centre of the last cell (750).

    Args:
        value: Coordinate in range 0-800.

    Returns:
        The centre coordinate of the containing cell.
    """
    return cell_index(value) * CELL_SIZE + CELL_HALF


def is_street_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street (a grid line)."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_block_center(x: int, y: int) -> bool:
    """Return True if the point is the centre of a block (cell interior)."""
    return x % CELL_SIZE == CELL_HALF and y % CELL_SIZE == CELL_HALF


def manhattan(a: Any, b: Any) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
