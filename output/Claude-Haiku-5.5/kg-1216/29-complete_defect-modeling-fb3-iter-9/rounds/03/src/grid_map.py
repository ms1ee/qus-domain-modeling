"""Grid coordinate system for the 800x800 map.

The map is an 8x8 grid of 100x100 unit cells. Coordinates are integers in
the range 0-800. A coordinate ``v`` belongs to grid index ``v // 100``
(800 is clamped to the last cell). Cell centers are located at
``index * 100 + 50``.

Streets: every even-indexed row and every even-indexed column of cells is a
street. A horizontal movement along a street row and a vertical movement
along a street column are preferred by the path planner.
"""

from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE

Point = Tuple[int, int]


def validate_coordinate(value) -> int:
    """Validate that ``value`` is an integer within 0-800.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as ``int``.

    Raises:
        TypeError: If the value is not an integer (booleans are rejected).
        ValueError: If the value is outside the 0-800 range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the 0-{MAP_SIZE} range")
    return value


def cell_index(value: int) -> int:
    """Return the grid index (0-7) of a coordinate.

    Abnormal values are clamped so that 800 maps to the last cell.
    """
    return min(max(int(value) // CELL_SIZE, 0), GRID_DIMENSION - 1)


def to_cell_center(x: int, y: int) -> Point:
    """Convert a raw coordinate to the center of its grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.
    """
    return (
        cell_index(x) * CELL_SIZE + CELL_SIZE // 2,
        cell_index(y) * CELL_SIZE + CELL_SIZE // 2,
    )


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan (street-grid) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street_row(row: int) -> bool:
    """Return True when the given cell row lies on a street."""
    return row % 2 == 0


def is_street_col(col: int) -> bool:
    """Return True when the given cell column lies on a street."""
    return col % 2 == 0


class Cell:
    """One 100x100 unit cell of the grid map."""

    __slots__ = ("row", "col", "center_x", "center_y", "is_street", "symbol")

    def __init__(self, row: int, col: int) -> None:
        """Create the cell at ``row``/``col`` and derive its attributes."""
        self.row = row
        self.col = col
        self.center_x = col * CELL_SIZE + CELL_SIZE // 2
        self.center_y = row * CELL_SIZE + CELL_SIZE // 2
        self.is_street = is_street_row(row) or is_street_col(col)
        self.symbol = "#" if self.is_street else "."

    def __repr__(self) -> str:
        return f"Cell(row={self.row}, col={self.col}, center=({self.center_x},{self.center_y}))"


class GridMap:
    """The 8x8 grid of cells representing the 800x800 coordinate system."""

    def __init__(self) -> None:
        """Build all 64 cells."""
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE
        self.grid_dimension = GRID_DIMENSION
        self.cells = [
            [Cell(r, c) for c in range(GRID_DIMENSION)]
            for r in range(GRID_DIMENSION)
        ]

    def cell_at(self, x: int, y: int) -> Cell:
        """Return the cell containing the coordinate ``(x, y)``."""
        return self.cells[cell_index(y)][cell_index(x)]

    def is_street_point_horizontal(self, y: int) -> bool:
        """Return True if a horizontal line at height ``y`` is a street."""
        return is_street_row(cell_index(y))

    def is_street_point_vertical(self, x: int) -> bool:
        """Return True if a vertical line at ``x`` is a street."""
        return is_street_col(cell_index(x))
