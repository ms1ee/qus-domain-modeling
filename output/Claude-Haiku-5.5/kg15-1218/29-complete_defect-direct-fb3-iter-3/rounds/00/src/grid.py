"""Coordinate system helpers for the 800x800 map divided into an 8x8 grid.

Each grid cell is 100x100 units. Grid lines (streets) lie at coordinates that
are multiples of 100. Cell centres lie at coordinates of the form 100*k + 50.
"""

from typing import Sequence, Tuple

MAP_SIZE = 800
GRID_SIZE = 8
CELL_SIZE = MAP_SIZE // GRID_SIZE  # 100 units per cell
COORD_MIN = 0
COORD_MAX = MAP_SIZE

Point = Tuple[int, int]


def validate_coordinate(value, name: str = "coordinate") -> int:
    """Validate a single map coordinate.

    Args:
        value: The value to validate. Must be an ``int`` (bool is rejected).
        name: Human readable name used in error messages.

    Returns:
        The validated integer value.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside the range 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    if not COORD_MIN <= value <= COORD_MAX:
        raise ValueError(
            f"{name} {value} is outside the allowed range "
            f"{COORD_MIN}-{COORD_MAX}"
        )
    return value


def validate_position(pos: Sequence) -> Point:
    """Validate an ``(x, y)`` position.

    Args:
        pos: A sequence of two integers.

    Returns:
        A tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the sequence does not contain exactly two values.
        TypeError: If a value is not an integer.
    """
    if len(pos) != 2:
        raise ValueError(f"position must have 2 values, got {len(pos)}")
    return (validate_coordinate(pos[0], "x"), validate_coordinate(pos[1], "y"))


def cell_index(value: int) -> int:
    """Return the grid index (0-7) that contains a coordinate value.

    The coordinate 800 (the map edge) is mapped into the last cell.
    """
    return min(value // CELL_SIZE, GRID_SIZE - 1)


def to_cell_center(pos: Sequence) -> Point:
    """Convert a raw map position into the centre of its grid cell.

    Uses ``center = (coord // 100) * 100 + 50``.

    Args:
        pos: Raw ``(x, y)`` position in the range 0-800.

    Returns:
        The cell centre ``(x, y)``.
    """
    x, y = validate_position(pos)
    half = CELL_SIZE // 2
    return (cell_index(x) * CELL_SIZE + half, cell_index(y) * CELL_SIZE + half)


def cell_of(pos: Sequence) -> Point:
    """Return the ``(column, row)`` grid cell index for a position."""
    x, y = pos
    return (cell_index(x), cell_index(y))


def is_street_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line)."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(a: Sequence, b: Sequence) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
