"""Coordinate system and grid helpers.

The map is 800x800 units divided into an 8x8 grid of 100x100 cells.
Each cell has a node at its centre: ``center = index * 100 + 50``.
Streets run along the lines connecting neighbouring cell centres.
"""

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = 800
CELL_HALF = 50


class ValidationError(ValueError):
    """Raised when user supplied data fails validation."""


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer within ``0..MAP_SIZE``.

    Args:
        value: The candidate coordinate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer value.

    Raises:
        ValidationError: If the value is not an integer or out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValidationError(
            f"{name} must be in range 0-{MAP_SIZE}, got {value}"
        )
    return value


def cell_index(value):
    """Return the grid index (0..7) of a map coordinate.

    Out-of-range values are clamped to the map boundary so abnormal
    coordinates never produce an invalid cell.
    """
    return min(max(int(value) // CELL_SIZE, 0), GRID_SIZE - 1)


def cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Implements ``center = (value // 100) * 100 + 50`` with boundary clamping.
    """
    return cell_index(value) * CELL_SIZE + CELL_HALF


def snap_point(x, y):
    """Convert an arbitrary map point to the centre of its grid cell."""
    return (cell_center(x), cell_center(y))


def node_index(x, y):
    """Return the ``(i, j)`` grid node index for a map point."""
    return (cell_index(x), cell_index(y))


def index_center(i, j):
    """Return the map coordinate of the centre of grid node ``(i, j)``."""
    return (i * CELL_SIZE + CELL_HALF, j * CELL_SIZE + CELL_HALF)


def manhattan(a, b):
    """Return the Manhattan distance between two ``(x, y)`` points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
