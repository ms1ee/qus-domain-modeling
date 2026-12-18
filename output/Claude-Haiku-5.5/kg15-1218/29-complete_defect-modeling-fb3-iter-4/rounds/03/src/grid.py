"""Grid geometry helpers for the 800x800 map divided into an 8x8 grid.

Each 100x100 unit is one grid cell. Orders are converted to cell centers
using ``center = (value // 100) * 100 + 50``. Streets run through the cell
center lines, so every cell center lies on the street network.
"""

from typing import Iterable, List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE
CELL_HALF = CELL_SIZE // 2

Point = Tuple[int, int]
CellIndex = Tuple[int, int]


def is_valid_coordinate(value: object) -> bool:
    """Check that ``value`` is an integer within the 0-800 map range.

    Args:
        value: Candidate coordinate.

    Returns:
        ``True`` when the value is an int (not bool) in ``[0, MAP_SIZE]``.
    """
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAP_SIZE


def cell_index(value: int) -> int:
    """Return the grid index (0-7) of a map coordinate.

    Abnormal boundary values are clamped: 800 maps to the last cell.

    Args:
        value: Map coordinate in units.

    Returns:
        Grid index in ``[0, GRID_SIZE - 1]``.
    """
    index = value // CELL_SIZE
    return min(max(index, 0), GRID_SIZE - 1)


def cell_center(value: int) -> int:
    """Convert a map coordinate to the center of its grid cell.

    Args:
        value: Map coordinate in units.

    Returns:
        ``(value // 100) * 100 + 50`` with boundary clamping.
    """
    return cell_index(value) * CELL_SIZE + CELL_HALF


def to_cell_center(x: int, y: int) -> Point:
    """Convert an ``(x, y)`` map coordinate to its cell-center point.

    Args:
        x: Horizontal map coordinate.
        y: Vertical map coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return cell_center(x), cell_center(y)


def is_street(x: int, y: int) -> bool:
    """Return ``True`` when the point lies on a street.

    Streets are the grid lines through cell centers, so a point is on a
    street when its x or y coordinate aligns with one of those lines.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.
    """
    return (x - CELL_HALF) % CELL_SIZE == 0 or (y - CELL_HALF) % CELL_SIZE == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan (street) distance between two points.

    Args:
        a: First point.
        b: Second point.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def expand_path_cells(points: Iterable[Point]) -> List[CellIndex]:
    """Expand a polyline of map points into the ordered grid cells it crosses.

    Consecutive points are connected by moving horizontally first and then
    vertically, which follows the street network.

    Args:
        points: Ordered map points (cell centers or corners).

    Returns:
        Ordered list of ``(grid_x, grid_y)`` cell indices without duplicates
        for consecutive repeated cells.
    """
    cells: List[CellIndex] = []
    previous = None
    for point in points:
        current = (cell_index(point[0]), cell_index(point[1]))
        if previous is None:
            cells.append(current)
            previous = current
            continue
        cursor = previous
        while cursor[0] != current[0]:
            step = 1 if current[0] > cursor[0] else -1
            cursor = (cursor[0] + step, cursor[1])
            cells.append(cursor)
        while cursor[1] != current[1]:
            step = 1 if current[1] > cursor[1] else -1
            cursor = (cursor[0], cursor[1] + step)
            cells.append(cursor)
        previous = cursor
    return cells
