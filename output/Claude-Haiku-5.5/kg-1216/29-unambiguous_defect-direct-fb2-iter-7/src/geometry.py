"""Coordinate helpers for the 800x800 map with 100-unit grid cells."""

from typing import Tuple

from config import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]


def is_valid_coordinate(value: int) -> bool:
    """Return True if ``value`` is an integer within the map bounds."""
    return isinstance(value, int) and 0 <= value <= MAP_SIZE


def clamp_coordinate(value: int) -> int:
    """Clamp ``value`` into the range 0..MAP_SIZE."""
    return max(0, min(MAP_SIZE, int(value)))


def snap_to_node(value: int) -> int:
    """Snap a coordinate to the nearest multiple of CELL_SIZE within bounds."""
    half = CELL_SIZE // 2
    snapped = ((int(value) + half) // CELL_SIZE) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


def to_grid_point(x: int, y: int) -> Point:
    """Convert raw user coordinates into a valid street intersection point.

    Out-of-range values are clamped first, then snapped to the nearest
    integer hundred (restaurant / customer locations).
    """
    return (snap_to_node(clamp_coordinate(x)), snap_to_node(clamp_coordinate(y)))


def cell_center(x: int, y: int) -> Point:
    """Return the center of the grid cell containing (x, y).

    Uses ``center_x = (grid_x // 100) * 100 + 50``.
    """
    max_cell = MAP_SIZE // CELL_SIZE - 1
    cx = min(clamp_coordinate(x) // CELL_SIZE, max_cell)
    cy = min(clamp_coordinate(y) // CELL_SIZE, max_cell)
    half = CELL_SIZE // 2
    return (cx * CELL_SIZE + half, cy * CELL_SIZE + half)


def is_intersection(point: Point) -> bool:
    """Return True if both coordinates are multiples of the cell size."""
    return point[0] % CELL_SIZE == 0 and point[1] % CELL_SIZE == 0


def is_on_street(point: Point) -> bool:
    """Return True if the point lies on a horizontal or vertical street."""
    return point[0] % CELL_SIZE == 0 or point[1] % CELL_SIZE == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
