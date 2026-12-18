"""Grid geometry helpers for the 8x8 food delivery map.

The map is an 800x800 unit plane split into 8x8 cells of 100x100 units.
Restaurant and customer coordinates are snapped to cell centres using
``center = (index * 100) + 50``. Streets run through those centre lines,
so every street point satisfies ``x % 100 == 50`` or ``y % 100 == 50``.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = 50


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: The candidate coordinate.
        name: Human-readable name used in error messages.

    Returns:
        The validated integer value.

    Raises:
        TypeError: If ``value`` is not an integer (booleans are rejected).
        ValueError: If ``value`` is outside the range 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
    return value


def cell_index(value):
    """Return the grid index (0-7) of a coordinate value.

    Out-of-range values are clamped into the map before conversion, which
    makes the function safe for abnormal coordinates.

    Args:
        value: A coordinate along one axis.

    Returns:
        The grid index along that axis, between 0 and ``GRID_SIZE - 1``.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return min(clamped // CELL_SIZE, GRID_SIZE - 1)


def cell_center(index):
    """Return the centre coordinate of the cell with the given index.

    Args:
        index: Grid index along one axis.

    Returns:
        The centre coordinate, ``index * 100 + 50``.
    """
    return index * CELL_SIZE + CELL_CENTER_OFFSET


def to_cell_center(x, y):
    """Snap an input coordinate pair to the centre of its grid cell.

    Args:
        x: Input x coordinate (0-800).
        y: Input y coordinate (0-800).

    Returns:
        A tuple ``(center_x, center_y)``.
    """
    return (cell_center(cell_index(x)), cell_center(cell_index(y)))


def is_street(x, y):
    """Return True if the point lies on a street (a cell centre line).

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True when the point is on a horizontal or vertical street.
    """
    return (x % CELL_SIZE == CELL_CENTER_OFFSET
            or y % CELL_SIZE == CELL_CENTER_OFFSET)


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.

    Returns:
        The sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
