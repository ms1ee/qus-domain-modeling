"""Coordinate system helpers for the 8x8 food delivery grid.

The map is 800x800 units. It is divided into 8x8 cells of 100x100 units.
Input coordinates are snapped to the centre of the cell that contains them.
"""

from typing import Iterable, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
CELL_CENTER_OFFSET = 50
MIN_COORD = 0
MAX_COORD = MAP_SIZE


def validate_coordinate(value) -> int:
    """Validate that a coordinate is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer coordinate.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"coordinate {value} is out of range {MIN_COORD}-{MAX_COORD}"
        )
    return value


def to_cell_center(value: int) -> int:
    """Convert a raw coordinate to the centre of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. Value 800 belongs to the
    last cell (index 7).

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        The cell-centre coordinate.
    """
    validate_coordinate(value)
    cell = min(value // CELL_SIZE, GRID_DIMENSION - 1)
    return cell * CELL_SIZE + CELL_CENTER_OFFSET


def to_cell_center_point(x: int, y: int) -> Tuple[int, int]:
    """Convert a raw (x, y) point to the centre of its grid cell.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return to_cell_center(x), to_cell_center(y)


def cell_index(point: Tuple[int, int]) -> Tuple[int, int]:
    """Return the (column, row) grid index for a point.

    Args:
        point: An (x, y) point.

    Returns:
        Tuple ``(column, row)`` with values in 0-7.
    """
    col = min(max(point[0] // CELL_SIZE, 0), GRID_DIMENSION - 1)
    row = min(max(point[1] // CELL_SIZE, 0), GRID_DIMENSION - 1)
    return col, row


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(points: Iterable[Tuple[int, int]]) -> int:
    """Return the total Manhattan length of a polyline.

    Args:
        points: Ordered sequence of points.

    Returns:
        Total length in units.
    """
    pts = list(points)
    return sum(manhattan(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
