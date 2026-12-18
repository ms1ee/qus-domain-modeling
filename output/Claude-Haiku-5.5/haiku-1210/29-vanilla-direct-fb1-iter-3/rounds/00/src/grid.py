"""Grid geometry helpers for the 800x800 dispatch map.

The map is an 8x8 grid of 100x100 unit cells. Points whose x or y coordinate
is a multiple of 100 lie on streets. Input coordinates are converted to the
centre point of their cell with ``to_cell_center``.
"""

import math
from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
COORD_MIN = 0
COORD_MAX = MAP_SIZE
SPAWN_POINT = (435, 385)
RIDER_SPEED = 10

Point = Tuple[int, int]


def validate_coordinate(value, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: The value to validate.
        name: Human-readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    if not COORD_MIN <= value <= COORD_MAX:
        raise ValueError(
            f"{name} {value} is out of range {COORD_MIN}-{COORD_MAX}"
        )
    return value


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the centre of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``; the cell index is clamped
    so that the map edge (800) maps to the last cell.

    Args:
        value: A coordinate in the range 0-800.

    Returns:
        The centre coordinate of the containing cell.
    """
    cell = min(max(value, 0) // CELL_SIZE, GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(x: int, y: int) -> Point:
    """Convert an (x, y) pair to the centre point of its grid cell.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        A tuple ``(center_x, center_y)``.
    """
    return (to_cell_center(x), to_cell_center(y))


def is_street(x: int, y: int) -> bool:
    """Return True when the point lies on a street (grid line).

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def euclidean(a: Point, b: Point) -> float:
    """Return the Euclidean distance between two points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan (street-grid) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
