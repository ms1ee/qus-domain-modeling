"""Coordinate grid helpers for the 8x8 food delivery map.

The map spans 800x800 units split into 8x8 cells of 100 units. Streets run
along every 100-unit grid line, so street intersections (nodes) lie at
multiples of 100. Restaurants and customers are located at cell centers
(``hundreds + 50``).
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
HALF_CELL = CELL_SIZE // 2


def is_valid_coordinate(value):
    """Return True when ``value`` is an integer within the map bounds.

    Args:
        value: Candidate coordinate.

    Returns:
        bool: True for integers in ``[0, MAP_SIZE]``.
    """
    return (isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value <= MAP_SIZE)


def clamp(value):
    """Clamp a value into the map range ``[0, MAP_SIZE]`` as an int.

    Args:
        value: Numeric coordinate.

    Returns:
        int: Clamped coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def cell_index(value):
    """Return the grid cell index (0-7) containing a coordinate.

    Args:
        value: Coordinate along one axis.

    Returns:
        int: Cell index clamped to ``[0, GRID_DIM - 1]``.
    """
    return min(max(int(value) // CELL_SIZE, 0), GRID_DIM - 1)


def cell_center(value):
    """Return the center coordinate of the cell containing ``value``.

    Implements ``center = (value // 100) * 100 + 50`` with boundary clamping.

    Args:
        value: Coordinate along one axis.

    Returns:
        int: Center coordinate of the cell.
    """
    return cell_index(value) * CELL_SIZE + HALF_CELL


def snap_to_node(value):
    """Return the nearest street intersection coordinate for ``value``.

    Args:
        value: Coordinate along one axis.

    Returns:
        int: Multiple of 100 within the map bounds.
    """
    return clamp((int(value) + HALF_CELL) // CELL_SIZE * CELL_SIZE)


def cell_center_point(x, y):
    """Return the grid cell center point for a coordinate pair.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        tuple[int, int]: Cell center point.
    """
    return (cell_center(x), cell_center(y))


def node_point(x, y):
    """Return the nearest street intersection for a coordinate pair.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        tuple[int, int]: Intersection point on the street lattice.
    """
    return (snap_to_node(x), snap_to_node(y))


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Point ``(x, y)``.
        b: Point ``(x, y)``.

    Returns:
        int: Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_on_street(x, y):
    """Return True when the point lies on a street grid line.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        bool: True if x or y is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def cell_label(point):
    """Return the ``(column, row)`` cell indices of a point.

    Args:
        point: Point ``(x, y)``.

    Returns:
        tuple[int, int]: Cell indices, both in ``[0, 7]``.
    """
    return (cell_index(point[0]), cell_index(point[1]))
