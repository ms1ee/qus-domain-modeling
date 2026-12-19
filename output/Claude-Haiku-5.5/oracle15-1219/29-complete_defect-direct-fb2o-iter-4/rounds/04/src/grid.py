"""Grid geometry helpers for the 800x800 map split into an 8x8 grid.

Each grid cell is 100x100 units. Streets run along the grid lines whose
coordinates are multiples of 100. Cell centres lie at 50 + 100*k.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = 50


def validate_coordinate(value):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: The coordinate to check.

    Returns:
        int: The validated coordinate.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if value < 0 or value > MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def grid_index(value):
    """Return the grid index (0-7) that contains the coordinate ``value``.

    Coordinates equal to the map edge (800) map to the last cell.
    """
    return min(int(value) // CELL_SIZE, GRID_SIZE - 1)


def cell_center(x, y):
    """Convert input coordinates to the centre point of their grid cell.

    Uses ``center = (grid // 100) * 100 + 50`` for each axis.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        tuple[int, int]: Centre point of the containing cell.
    """
    return (
        grid_index(x) * CELL_SIZE + CELL_CENTER_OFFSET,
        grid_index(y) * CELL_SIZE + CELL_CENTER_OFFSET,
    )


def snap_to_intersection(x, y):
    """Snap a point to the nearest street intersection.

    Ties (exactly 50 units away) are resolved toward the higher grid line.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        tuple[int, int]: Intersection coordinates (multiples of 100).
    """
    def _snap(value):
        snapped = ((int(value) + CELL_CENTER_OFFSET) // CELL_SIZE) * CELL_SIZE
        return min(max(snapped, 0), MAP_SIZE)

    return (_snap(x), _snap(y))


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
