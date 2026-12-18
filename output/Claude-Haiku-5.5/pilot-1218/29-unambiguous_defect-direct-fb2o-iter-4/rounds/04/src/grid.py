"""Grid geometry helpers for the 800x800 dispatch map.

The map is divided into an 8x8 grid of 100x100 cells. Street lines run along
the multiples of 100 (the 9x9 lattice of intersections). Restaurants and
customers are placed at cell centers (``index * 100 + 50``).
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_HALF = 50


def is_valid_coord(value):
    """Check that a value is an integer within the map bounds.

    Args:
        value: Candidate coordinate.

    Returns:
        bool: True if ``value`` is an int in the range 0-800.
    """
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAP_SIZE


def cell_index(value):
    """Convert a coordinate to its grid cell index, clamped to 0-7.

    Args:
        value (int): Map coordinate.

    Returns:
        int: Cell index along one axis.
    """
    return min(max(value // CELL_SIZE, 0), GRID_DIM - 1)


def cell_center(x, y):
    """Convert input coordinates to the center of their grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x (int): X coordinate.
        y (int): Y coordinate.

    Returns:
        tuple[int, int]: Cell center ``(cx, cy)``.
    """
    return (cell_index(x) * CELL_SIZE + CELL_HALF,
            cell_index(y) * CELL_SIZE + CELL_HALF)


def is_lattice(x, y):
    """Return True if the point is an intersection of two street lines.

    Args:
        x (int): X coordinate.
        y (int): Y coordinate.

    Returns:
        bool: True for points at integer hundreds on both axes.
    """
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def is_street(x, y):
    """Return True if the point lies on a street (a grid line).

    Args:
        x (int): X coordinate.
        y (int): Y coordinate.

    Returns:
        bool: True if x or y is a multiple of 100.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def lattice_points():
    """Return every intersection point of the street network.

    Returns:
        list[tuple[int, int]]: 81 lattice points.
    """
    return [(i * CELL_SIZE, j * CELL_SIZE)
            for i in range(GRID_DIM + 1)
            for j in range(GRID_DIM + 1)]


def manhattan(a, b):
    """Manhattan distance between two points.

    Args:
        a (tuple[int, int]): First point.
        b (tuple[int, int]): Second point.

    Returns:
        int: ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def sign(value):
    """Return the sign of a number.

    Args:
        value (int | float): Input number.

    Returns:
        int: -1, 0 or 1.
    """
    return (value > 0) - (value < 0)
