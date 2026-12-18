"""Grid geometry helpers: coordinate validation, snapping and street tests.

Geometry conventions used throughout the simulator:

* Restaurants and customers sit at cell centres: ``50 + 100 * k``.
* Streets are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``.
* Riders may only be spawned on streets.
"""

from config import CELL_SIZE, GRID_DIM, MAP_SIZE, MAX_COORD, MIN_COORD


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer inside the map bounds.

    Args:
        value: Candidate coordinate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer value.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"{name} {value} is out of range [{MIN_COORD}, {MAX_COORD}]"
        )
    return value


def snap_axis(value):
    """Convert a single axis coordinate to the centre of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``. Abnormal values are
    clamped into the 8x8 grid first (for example 800 maps to cell 7).

    Args:
        value: Axis coordinate (any integer-like number).

    Returns:
        Centre coordinate of the cell along this axis.
    """
    index = int(value) // CELL_SIZE
    index = min(max(index, 0), GRID_DIM - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def snap_to_cell_center(x, y):
    """Snap a point to the centre of the grid cell that contains it.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return snap_axis(x), snap_axis(y)


def cell_index(x, y):
    """Return the zero-based ``(column, row)`` index of the cell at ``(x, y)``.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        Tuple ``(column, row)`` with both values in ``[0, GRID_DIM - 1]``.
    """
    col = min(max(int(x) // CELL_SIZE, 0), GRID_DIM - 1)
    row = min(max(int(y) // CELL_SIZE, 0), GRID_DIM - 1)
    return col, row


def is_on_street(x, y):
    """Return True when the point lies on a street (grid line).

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_in_map(x, y):
    """Return True when the point lies within the 0..800 map area."""
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def manhattan(a, b):
    """Return the Manhattan (grid) distance between points ``a`` and ``b``."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
