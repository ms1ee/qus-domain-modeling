"""Grid geometry helpers for the 8x8 delivery map (800x800 units).

Streets run along every multiple of 100 on either axis. Points where both
coordinates are multiples of 100 are intersections, which is where
restaurants and customers are located and where riders may be placed.
"""

from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
DIMENSION = 8
CELL_CENTER_OFFSET = 50

Point = Tuple[int, int]


def clamp(value: int, low: int, high: int) -> int:
    """Clamp ``value`` into the closed interval [low, high]."""
    return max(low, min(high, value))


def is_valid_coordinate(value) -> bool:
    """Return True if ``value`` is an integer (not bool) within 0-800."""
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAP_SIZE


def snap_coordinate(value: int) -> int:
    """Snap a single coordinate to the nearest multiple of 100 within 0-800.

    Args:
        value: Raw coordinate value.

    Returns:
        The nearest grid line coordinate.
    """
    snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
    return clamp(snapped, 0, MAP_SIZE)


def snap_point(x: int, y: int) -> Point:
    """Snap an (x, y) point to the nearest street intersection."""
    return snap_coordinate(x), snap_coordinate(y)


def is_intersection(x: int, y: int) -> bool:
    """Return True if both coordinates lie on grid lines (multiples of 100)."""
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def is_road(x: int, y: int) -> bool:
    """Return True if the point lies on a street inside the map.

    A point is on a road when its x or y coordinate is a multiple of 100.
    """
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        return False
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def cell_index(x: int, y: int) -> Point:
    """Return the (column, row) grid cell index containing point (x, y)."""
    limit = DIMENSION - 1
    return clamp(x // CELL_SIZE, 0, limit), clamp(y // CELL_SIZE, 0, limit)


def cell_center(value: int) -> int:
    """Return the cell-center coordinate for a grid coordinate.

    Implements ``center = (value // 100) * 100 + 50``.
    """
    return (value // CELL_SIZE) * CELL_SIZE + CELL_CENTER_OFFSET


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def intersections() -> List[Point]:
    """Return all street intersections (9x9 lattice including borders)."""
    step = CELL_SIZE
    return [(x, y) for x in range(0, MAP_SIZE + 1, step) for y in range(0, MAP_SIZE + 1, step)]


class GridCell:
    """A single 100x100 cell of the map.

    Attributes:
        grid_x: Left edge x coordinate of the cell.
        grid_y: Bottom edge y coordinate of the cell.
        center_x: Center x coordinate.
        center_y: Center y coordinate.
        is_road: True when the cell is bounded by streets (always true in
            this lattice layout; used by renderers).
    """

    __slots__ = ("grid_x", "grid_y", "center_x", "center_y", "is_road")

    def __init__(self, grid_x: int, grid_y: int) -> None:
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.center_x = cell_center(grid_x)
        self.center_y = cell_center(grid_y)
        self.is_road = True


class Grid:
    """The 8x8 grid of cells covering the 800x800 map."""

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE,
                 dimension: int = DIMENSION) -> None:
        """Build all cells of the grid.

        Args:
            map_size: Total map width/height in units.
            cell_size: Width/height of one cell in units.
            dimension: Number of cells per row and column.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.dimension = dimension
        self.cells = [
            GridCell(col * cell_size, row * cell_size)
            for row in range(dimension)
            for col in range(dimension)
        ]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell that contains point (x, y)."""
        col, row = cell_index(x, y)
        return self.cells[row * self.dimension + col]
