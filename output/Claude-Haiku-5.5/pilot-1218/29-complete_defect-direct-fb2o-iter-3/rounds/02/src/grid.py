"""Coordinate system helpers for the 800x800 map with an 8x8 cell grid.

Each cell is 100x100 units. Street lines lie at multiples of 100 (0 to 800
inclusive). Input coordinates are converted to the centre of their cell with
``center = (value // 100) * 100 + 50``. A coordinate of 800 belongs to the last
cell (index 7), so its centre is 750.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8


class CoordinateError(ValueError):
    """Raised when a coordinate is not an integer or lies outside 0-800."""


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        CoordinateError: If the value is not an int or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise CoordinateError(f"{name} must be an integer, got {value!r}.")
    if value < 0 or value > MAP_SIZE:
        raise CoordinateError(
            f"{name} {value} is out of range 0-{MAP_SIZE}."
        )
    return value


def cell_index(value):
    """Return the grid cell index (0-7) containing a coordinate.

    Abnormal values are clamped into the map so that boundary values stay
    valid.
    """
    index = value // CELL_SIZE
    return min(max(index, 0), GRID_SIZE - 1)


def cell_center(value):
    """Return the centre coordinate of the cell that contains ``value``."""
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_grid_center(x, y):
    """Convert raw map coordinates to the centre point of their cell.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    validate_coordinate(x, "x")
    validate_coordinate(y, "y")
    return (cell_center(x), cell_center(y))


def is_street(x, y):
    """Return True if the point lies on a street (grid line)."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0
