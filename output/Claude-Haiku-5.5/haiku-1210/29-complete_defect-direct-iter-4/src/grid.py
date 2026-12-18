"""Grid geometry helpers for the 800x800 map split into an 8x8 grid.

Each cell is 100x100 units. Cell ``(col, row)`` covers
``x in [col*100, col*100+100)`` and ``y in [row*100, row*100+100)``.
Rider and order positions are snapped to the cell centre
``center = (index // 100) * 100 + 50``. Coordinates equal to the map
edge (800) belong to the last cell.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE
HALF_CELL = CELL_SIZE // 2


def is_valid_coordinate(value):
    """Return True if ``value`` is an integer in the range 0-800.

    Args:
        value: Object to check.

    Returns:
        bool: True when the value is a valid map coordinate.
    """
    return (isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value <= MAP_SIZE)


def validate_point(point):
    """Validate a ``[x, y]`` pair and return it as a tuple of ints.

    Args:
        point: Sequence with exactly two integer coordinates.

    Returns:
        tuple: ``(x, y)`` as integers.

    Raises:
        ValueError: If the sequence is malformed or out of range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("a point must contain exactly two integers")
    x_value, y_value = point
    for value in (x_value, y_value):
        if not is_valid_coordinate(value):
            raise ValueError(
                f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return int(x_value), int(y_value)


def cell_index(value):
    """Return the grid index (0-7) for a single coordinate value.

    Abnormal values at or beyond the map edge are clamped into the grid.

    Args:
        value: Map coordinate (0-800).

    Returns:
        int: Grid index along one axis.
    """
    index = value // CELL_SIZE
    return max(0, min(GRID_DIM - 1, index))


def cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Args:
        value: Map coordinate along one axis.

    Returns:
        int: ``(index // 100) * 100 + 50`` with clamping.
    """
    return cell_index(value) * CELL_SIZE + HALF_CELL


def snap_to_center(x_value, y_value):
    """Snap a map position to the centre of its grid cell.

    Args:
        x_value: X coordinate.
        y_value: Y coordinate.

    Returns:
        tuple: ``(center_x, center_y)``.
    """
    return cell_center(x_value), cell_center(y_value)


def cell_of(x_value, y_value):
    """Return the ``(col, row)`` cell index containing a position.

    Args:
        x_value: X coordinate.
        y_value: Y coordinate.

    Returns:
        tuple: ``(col, row)`` with values in 0-7.
    """
    return cell_index(x_value), cell_index(y_value)


def center_of_cell(col, row):
    """Return the centre point of the cell ``(col, row)``.

    Args:
        col: Column index (0-7).
        row: Row index (0-7).

    Returns:
        tuple: ``(x, y)`` centre coordinates.
    """
    return col * CELL_SIZE + HALF_CELL, row * CELL_SIZE + HALF_CELL


def manhattan(point_a, point_b):
    """Return the Manhattan distance between two points.

    Args:
        point_a: ``(x, y)`` tuple.
        point_b: ``(x, y)`` tuple.

    Returns:
        int: ``|dx| + |dy|``.
    """
    return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])
