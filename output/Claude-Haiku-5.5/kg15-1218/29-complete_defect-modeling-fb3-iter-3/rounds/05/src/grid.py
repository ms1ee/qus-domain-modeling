"""Grid map and coordinate conversion helpers for the 800x800 area.

The map is an 8x8 grid of 100x100 unit cells. Cell centres lie on the
street lines (coordinates of the form 100k + 50), so every cell centre is
an intersection of two streets.
"""

from dataclasses import dataclass
from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CENTER_OFFSET = CELL_SIZE // 2

Point = Tuple[int, int]


@dataclass
class GridCell:
    """A single cell of the grid map.

    Attributes:
        grid_x: Column index of the cell (0-7).
        grid_y: Row index of the cell (0-7).
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int


class GridMap:
    """8x8 grid map composed of 64 :class:`GridCell` objects."""

    def __init__(self, width: int = GRID_SIZE, height: int = GRID_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create the grid and pre-compute every cell centre.

        Args:
            width: Number of columns.
            height: Number of rows.
            cell_size: Edge length of one cell in coordinate units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cells: List[List[GridCell]] = [
            [
                GridCell(
                    gx,
                    gy,
                    gx * cell_size + cell_size // 2,
                    gy * cell_size + cell_size // 2,
                )
                for gy in range(height)
            ]
            for gx in range(width)
        ]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing the coordinate ``(x, y)``.

        Args:
            x: X coordinate (0-800).
            y: Y coordinate (0-800).

        Returns:
            The matching :class:`GridCell`.
        """
        return self.cells[to_cell_index(x)][to_cell_index(y)]


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that a value is an integer inside the map range.

    Args:
        value: Value to validate.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
    return value


def coerce_coordinate(value: object, name: str = "coordinate") -> int:
    """Convert a numeric coordinate to an integer clamped to the map range.

    Integral numbers (including integral floats) are accepted. Values outside
    0-800 are clamped to the nearest map edge instead of being rejected, so
    abnormal coordinates are handled gracefully.

    Args:
        value: Numeric coordinate value.
        name: Label used in error messages.

    Returns:
        Integer coordinate in the range 0-800.

    Raises:
        TypeError: If the value is not a real number.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {value!r}")
    return min(max(int(round(value)), 0), MAP_SIZE)


def to_cell_index(value: int) -> int:
    """Convert a coordinate to a grid index, clamped to the map.

    Args:
        value: Coordinate value.

    Returns:
        Grid index between 0 and GRID_SIZE - 1.
    """
    return min(max(value // CELL_SIZE, 0), GRID_SIZE - 1)


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the centre coordinate of its cell.

    Implements ``center = (value // 100) * 100 + 50`` with clamping so that
    the boundary value 800 maps to the last cell centre (750).

    Args:
        value: Coordinate value (0-800).

    Returns:
        Centre coordinate of the containing cell.
    """
    return to_cell_index(value) * CELL_SIZE + CENTER_OFFSET


def cell_of(point: Point) -> Point:
    """Return the ``(grid_x, grid_y)`` indices of a point.

    Args:
        point: ``(x, y)`` coordinate pair.

    Returns:
        Tuple of grid indices.
    """
    return to_cell_index(point[0]), to_cell_index(point[1])


def is_street(x: int, y: int) -> bool:
    """Return True if the coordinate lies on a street line.

    Streets run through cell centres, so a point is on a street when either
    of its coordinates equals a cell centre line (x or y equals 100k + 50).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when the point is on a street.
    """
    return x % CELL_SIZE == CENTER_OFFSET or y % CELL_SIZE == CENTER_OFFSET
