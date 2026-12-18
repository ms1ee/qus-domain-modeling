"""Grid geometry helpers for the 800x800-unit, 8x8-cell city map.

Coordinate conventions used across the project:

* The map spans integer coordinates 0..800 on both axes.
* Each grid cell is 100x100 units; cell centres lie at ``n * 100 + 50``.
* Streets (roads) are the lines where ``x`` or ``y`` is a multiple of 100.
  Points where both coordinates are multiples of 100 are intersections.
  Restaurant and customer locations are the cell centres. Riders start at
  the midpoint of a street block, which is a road but not a location.
* Path planning operates on a lattice with spacing ``PLAN_STEP`` (10 units).
* Map rendering uses a coarser spacing ``STEP`` (50 units).
"""

import random

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
STEP = 50
PLAN_STEP = 10


def clamp(value, low, high):
    """Clamp ``value`` into the closed interval ``[low, high]``.

    Args:
        value: The number to clamp.
        low: Lower bound.
        high: Upper bound.

    Returns:
        The clamped value.
    """
    return max(low, min(high, value))


def is_valid_coordinate(value):
    """Check whether ``value`` is an integer inside the map bounds.

    Args:
        value: Candidate coordinate.

    Returns:
        True when ``value`` is an int (not bool) in ``0..MAP_SIZE``.
    """
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAP_SIZE


def cell_index(value):
    """Return the grid cell index (0..7) that contains ``value``.

    Args:
        value: A coordinate in map units.

    Returns:
        The cell index, clamped to the last cell for ``value == MAP_SIZE``.
    """
    return clamp(value // CELL_SIZE, 0, GRID_CELLS - 1)


def snap_to_cell_center(value):
    """Convert a raw coordinate to the centre of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``.

    Args:
        value: A coordinate in map units.

    Returns:
        The centre coordinate of the containing cell.
    """
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def snap_point(x, y):
    """Snap an ``(x, y)`` point to the centre of its grid cell.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        Tuple ``(centre_x, centre_y)``.
    """
    return snap_to_cell_center(x), snap_to_cell_center(y)


def is_road(x, y):
    """Return True if the point lies on a street inside the map.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        True for points whose x or y is a multiple of 100 within bounds.
    """
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        return False
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_location(x, y):
    """Return True if the point is a restaurant/customer location.

    Locations are points where both coordinates are multiples of 100.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        True for integer-hundred points.
    """
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.

    Returns:
        The sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def random_street_point(rng=None):
    """Pick a random street midpoint for a rider to start on.

    The point has one coordinate at a street line (multiple of 100) and the
    other at the middle of a block (``n * 100 + 50``). It is therefore a road
    point that is not a restaurant/customer location.

    Args:
        rng: Optional random generator object with ``choice`` and ``random``.

    Returns:
        Tuple ``(x, y)`` of integers on a street.
    """
    generator = rng or random
    fixed = generator.choice(range(0, MAP_SIZE + 1, CELL_SIZE))
    along = generator.choice(range(CELL_SIZE // 2, MAP_SIZE, CELL_SIZE))
    if generator.random() < 0.5:
        return fixed, along
    return along, fixed


def random_intersection(rng=None):
    """Pick a random street intersection on the map.

    Args:
        rng: Optional random generator object with a ``choice`` method.

    Returns:
        Tuple ``(x, y)`` where both coordinates are multiples of 100.
    """
    generator = rng or random
    values = range(0, MAP_SIZE + 1, CELL_SIZE)
    return generator.choice(values), generator.choice(values)
