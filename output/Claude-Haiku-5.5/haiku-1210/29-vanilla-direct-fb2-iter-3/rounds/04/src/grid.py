"""Grid coordinate helpers for the 800x800 map made of 8x8 cells.

Streets lie on grid lines: a point is on a road when its x or y coordinate
is a multiple of 100. Points whose x and y are both non-multiples of 100 lie
inside a cell and are not on a road. Cell centres are at 50, 150, ... 750.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_HALF = CELL_SIZE // 2


def is_valid_coord(value):
    """Return True if ``value`` is an int inside the map range 0..MAP_SIZE.

    Args:
        value: Candidate coordinate.

    Returns:
        bool: True when the value is a valid integer coordinate.
    """
    return (isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value <= MAP_SIZE)


def cell_index(value):
    """Return the grid cell index (0..7) that contains a coordinate.

    Args:
        value: Coordinate in map units.

    Returns:
        int: Cell index clamped to 0..GRID_DIM-1.
    """
    index = value // CELL_SIZE
    return max(0, min(index, GRID_DIM - 1))


def cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Implements ``center = (grid // 100) * 100 + 50`` with boundary clamping.

    Args:
        value: Coordinate in map units.

    Returns:
        int: Centre coordinate of the cell along that axis.
    """
    return cell_index(value) * CELL_SIZE + CELL_HALF


def to_cell_center(x, y):
    """Convert a raw point into the centre point of its grid cell.

    Args:
        x: Raw x coordinate (0..800).
        y: Raw y coordinate (0..800).

    Returns:
        tuple[int, int]: Cell centre (x, y).
    """
    return (cell_center(x), cell_center(y))


def is_road(x, y):
    """Return True if the point lies on a street.

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        bool: True when the point is inside the map and on a grid line.
    """
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        return False
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def nearest_road_point(x, y):
    """Return the closest street point reachable by an axis-aligned move.

    Args:
        x: x coordinate of an off-road point.
        y: y coordinate of an off-road point.

    Returns:
        tuple[int, int]: Nearest road point (Manhattan distance, ties keep
        candidate order).
    """
    low_x = (x // CELL_SIZE) * CELL_SIZE
    high_x = min(low_x + CELL_SIZE, MAP_SIZE) if x % CELL_SIZE else low_x
    low_y = (y // CELL_SIZE) * CELL_SIZE
    high_y = min(low_y + CELL_SIZE, MAP_SIZE) if y % CELL_SIZE else low_y
    candidates = [(low_x, y), (high_x, y), (x, low_y), (x, high_y)]
    valid = [point for point in candidates if is_road(*point)]
    return min(valid, key=lambda p: abs(p[0] - x) + abs(p[1] - y))
