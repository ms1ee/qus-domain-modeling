"""Grid geometry helpers for the 800x800 simulation map.

The map is divided into an 8x8 grid of 100x100 cells.

Layout conventions used by the simulator:
    * Streets (roads) are the grid lines: points whose x or y coordinate is
      a multiple of 100. Riders only ever stand on or move along streets.
    * Street intersections (both coordinates multiples of 100) are the nodes
      of the routing graph.
    * Restaurant and customer locations sit at cell centers
      (``center = cell_index * 100 + 50``). Each location is served from the
      top-left street intersection of its cell (its "access node").
"""

from typing import Iterable, List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
CELL_HALF = 50

Point = Tuple[int, int]


def clamp_coordinate(value: int) -> int:
    """Clamp a raw coordinate into the valid map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw integer coordinate (may be out of range).

    Returns:
        The coordinate limited to ``[0, 800]``.
    """
    return max(0, min(MAP_SIZE, int(value)))


def cell_index(value: int) -> int:
    """Return the 0-based grid cell index along one axis.

    Coordinates equal to 800 belong to the last cell (index 7).

    Args:
        value: Coordinate along one axis.

    Returns:
        Cell index in ``[0, 7]``.
    """
    return min(clamp_coordinate(value) // CELL_SIZE, GRID_CELLS - 1)


def to_cell_center(x: int, y: int) -> Point:
    """Snap an input coordinate to the center of its grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x: Input x coordinate (0-800).
        y: Input y coordinate (0-800).

    Returns:
        ``(center_x, center_y)`` of the containing cell.
    """
    return (cell_index(x) * CELL_SIZE + CELL_HALF,
            cell_index(y) * CELL_SIZE + CELL_HALF)


def access_node(center: Point) -> Point:
    """Return the street intersection used to reach a cell center.

    Args:
        center: Cell center point ``(x, y)``.

    Returns:
        Top-left street intersection of the cell, e.g. ``(100, 200)``.
    """
    cx, cy = center
    return (cell_index(cx) * CELL_SIZE, cell_index(cy) * CELL_SIZE)


def is_intersection(x: int, y: int) -> bool:
    """Return True if ``(x, y)`` is a street intersection inside the map.

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True when both coordinates are multiples of 100 within bounds.
    """
    return (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
            and x % CELL_SIZE == 0 and y % CELL_SIZE == 0)


def is_road(x: int, y: int) -> bool:
    """Return True if ``(x, y)`` lies on a street (grid line).

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True if the point is inside the map and on a grid line.
    """
    return (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
            and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0))


def road_nodes() -> List[Point]:
    """Return every street intersection of the map (9x9 = 81 nodes).

    Returns:
        List of ``(x, y)`` intersection points.
    """
    return [(x, y)
            for x in range(0, MAP_SIZE + 1, CELL_SIZE)
            for y in range(0, MAP_SIZE + 1, CELL_SIZE)]


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan (street) distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def route_length(route: Iterable[Point]) -> int:
    """Return the total Manhattan length of a polyline of points.

    Args:
        route: Ordered sequence of points.

    Returns:
        Sum of distances between consecutive points.
    """
    points = list(route)
    return sum(manhattan(a, b) for a, b in zip(points, points[1:]))


def cell_of(point: Point) -> Point:
    """Return the ``(column, row)`` grid cell index containing ``point``.

    Args:
        point: Point on the map.

    Returns:
        Tuple ``(column, row)`` with both values in ``[0, 7]``.
    """
    return (cell_index(point[0]), cell_index(point[1]))
