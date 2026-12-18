"""Grid geometry helpers for the 800x800 map split into 8x8 cells.

Each cell is 100x100 units. Streets run along the grid lines, i.e. every
point whose x or y coordinate is a multiple of 100 lies on a street.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 cells per axis
MIN_COORD = 0
MAX_COORD = MAP_SIZE


class CoordinateError(ValueError):
    """Raised when a coordinate is not an integer inside the map bounds."""


def validate_coordinate(value, name="coordinate"):
    """Validate a single integer coordinate.

    Args:
        value: The value to validate.
        name: Human-readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        CoordinateError: If the value is not an int or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise CoordinateError(f"{name} must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise CoordinateError(
            f"{name} must be between {MIN_COORD} and {MAX_COORD}, "
            f"got {value}"
        )
    return value


def validate_position(pos, name="position"):
    """Validate an ``(x, y)`` pair.

    Args:
        pos: Sequence of exactly two integers.
        name: Human-readable name used in error messages.

    Returns:
        A tuple ``(x, y)`` of validated integers.

    Raises:
        CoordinateError: If the sequence is malformed or out of range.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise CoordinateError(
            f"{name} must be a pair of coordinates"
        ) from None
    return (
        validate_coordinate(x, f"{name} x"),
        validate_coordinate(y, f"{name} y"),
    )


def cell_index(value):
    """Return the grid index (0-7) of a single coordinate value.

    Values equal to the map edge (800) are clamped to the last cell.
    """
    return min(value // CELL_SIZE, GRID_CELLS - 1)


def cell_of(x, y):
    """Return the ``(column, row)`` grid cell containing ``(x, y)``."""
    return (cell_index(x), cell_index(y))


def cell_center(x, y):
    """Return the centre point of the cell containing ``(x, y)``.

    Uses ``center = (grid // 100) * 100 + 50`` for each axis.
    """
    col, row = cell_of(x, y)
    return (col * CELL_SIZE + CELL_SIZE // 2,
            row * CELL_SIZE + CELL_SIZE // 2)


def access_point(x, y):
    """Return the street intersection used to enter the cell of ``(x, y)``.

    The access point is the lower-left corner of the containing cell, which
    always lies on a street. Riders drive to this point to serve a location.
    """
    col, row = cell_of(x, y)
    return (col * CELL_SIZE, row * CELL_SIZE)


def snap_to_street_line(value):
    """Round a single coordinate to the nearest street line (multiple of 100)."""
    snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return max(MIN_COORD, min(MAX_COORD, snapped))


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
