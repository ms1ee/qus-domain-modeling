"""Grid coordinate system helpers.

The simulated city is an 800x800 unit square divided into an 8x8 grid of
100x100 unit cells. Raw coordinates are snapped to cell centres using
``center = (value // 100) * 100 + 50``. Values at or beyond the map edge are
clamped to the last cell so that the centre always stays inside the map.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_HALF = CELL_SIZE // 2


def is_valid_coordinate(value):
    """Check whether a value is an integer coordinate in [0, MAP_SIZE].

    Args:
        value: Any Python object.

    Returns:
        True if ``value`` is an int (not bool) between 0 and 800 inclusive.
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= MAP_SIZE
    )


def validate_coordinate(value, name="coordinate"):
    """Validate a coordinate and return it unchanged.

    Args:
        value: Coordinate to validate.
        name: Label used in the error message.

    Returns:
        The validated value.

    Raises:
        ValueError: If the value is not an integer within the map range.
    """
    if not is_valid_coordinate(value):
        raise ValueError(
            f"{name} must be an integer between 0 and {MAP_SIZE}, got {value!r}"
        )
    return value


def to_cell_index(value):
    """Return the grid cell index (0-7) containing a raw coordinate.

    Args:
        value: Raw coordinate in map units.

    Returns:
        Cell index clamped to the range [0, GRID_DIM - 1].
    """
    index = int(value) // CELL_SIZE
    return min(max(index, 0), GRID_DIM - 1)


def cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Args:
        value: Raw coordinate in map units.

    Returns:
        ``(index * 100) + 50`` for the containing cell.
    """
    return to_cell_index(value) * CELL_SIZE + CELL_HALF


def to_grid_point(x, y):
    """Convert a raw map point to the centre point of its grid cell.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (cell_center(x), cell_center(y))


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.

    Returns:
        Sum of absolute differences along x and y.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
