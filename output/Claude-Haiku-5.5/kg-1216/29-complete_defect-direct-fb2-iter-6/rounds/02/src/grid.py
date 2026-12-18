"""Coordinate system and grid geometry for the dispatch simulator.

The city is an 800x800 coordinate plane divided into an 8x8 grid of
100x100 cells. Riders, restaurants and customers are placed at cell centres
(``center = index * 100 + 50``). Streets are the grid lines between adjacent
cells, so every rider movement is axis-aligned along a street.
"""

from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_HALF = CELL_SIZE // 2

Point = Tuple[int, int]
Cell = Tuple[int, int]


def is_valid_coordinate(value) -> bool:
    """Return True if ``value`` is an integer within the map range 0-800.

    Booleans are rejected even though they are integer subclasses.
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= MAP_SIZE
    )


def clamp_coordinate(value) -> int:
    """Clamp a numeric coordinate into the map range and return an int."""
    return max(0, min(MAP_SIZE, int(value)))


def cell_index(value) -> int:
    """Return the grid index (0-7) of a coordinate.

    Coordinates equal to 800 belong to the last cell (index 7), since the
    raw formula ``800 // 100`` would otherwise fall outside the grid.
    """
    index = clamp_coordinate(value) // CELL_SIZE
    return min(index, GRID_DIM - 1)


def cell_center(value) -> int:
    """Return the centre coordinate of the cell containing ``value``.

    Implements ``center = (index) * 100 + 50``.
    """
    return cell_index(value) * CELL_SIZE + CELL_HALF


def to_grid_point(x, y) -> Point:
    """Convert raw map coordinates into the grid cell centre point."""
    return (cell_center(x), cell_center(y))


def point_to_cell(point: Point) -> Cell:
    """Return the (column, row) cell index that contains ``point``."""
    return (cell_index(point[0]), cell_index(point[1]))


def cell_to_point(cell: Cell) -> Point:
    """Return the centre point of a (column, row) cell."""
    return (cell[0] * CELL_SIZE + CELL_HALF, cell[1] * CELL_SIZE + CELL_HALF)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan (street-following) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
