"""Grid geometry helpers for the 800x800 delivery map.

The map is an 800x800 coordinate system divided into an 8x8 grid of
100x100 unit cells. Points whose coordinates are multiples of 100 are
intersections (restaurant and customer locations are placed on them).
A point lies on a street when its x or y coordinate is a multiple of 100.
"""

from __future__ import annotations

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
MIN_COORD = 0
MAX_COORD = MAP_SIZE

Point = tuple[int, int]


def is_in_bounds(x: int, y: int) -> bool:
    """Return True if the point lies inside the 0-800 map range.

    Args:
        x: X coordinate.
        y: Y coordinate.
    """
    return MIN_COORD <= x <= MAX_COORD and MIN_COORD <= y <= MAX_COORD


def _snap_axis(value: int) -> int:
    """Round one axis value to the nearest multiple of CELL_SIZE and clamp it."""
    snapped = ((int(value) + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return max(MIN_COORD, min(MAX_COORD, snapped))


def snap_point(x: int, y: int) -> Point:
    """Snap an input point to the nearest street intersection.

    Args:
        x: Raw X coordinate.
        y: Raw Y coordinate.

    Returns:
        ``(x, y)`` with both values rounded to multiples of 100 and clamped
        to the map range.
    """
    return _snap_axis(x), _snap_axis(y)


def is_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line)."""
    if not is_in_bounds(x, y):
        return False
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_intersection(x: int, y: int) -> bool:
    """Return True if the point is a street intersection (node)."""
    if not is_in_bounds(x, y):
        return False
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def cell_of(x: int, y: int) -> tuple[int, int]:
    """Return the ``(column, row)`` grid cell that contains a point.

    Points on the far edge (800) are assigned to the last cell.
    """
    col = min(max(x, 0) // CELL_SIZE, GRID_DIMENSION - 1)
    row = min(max(y, 0) // CELL_SIZE, GRID_DIMENSION - 1)
    return col, row


def cell_center(x: int, y: int) -> Point:
    """Return the center point of the grid cell containing ``(x, y)``.

    Uses ``center = (grid // 100) * 100 + 50`` for each axis.
    """
    col, row = cell_of(x, y)
    return col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE + CELL_SIZE // 2


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def all_intersections() -> list[Point]:
    """Return every street intersection on the map (9x9 nodes)."""
    values = range(MIN_COORD, MAX_COORD + 1, CELL_SIZE)
    return [(x, y) for x in values for y in values]
