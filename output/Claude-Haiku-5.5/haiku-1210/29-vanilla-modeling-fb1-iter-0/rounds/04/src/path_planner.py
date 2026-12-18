"""Grid-based path planning for riders on the 800x800 map.

The map is an 8x8 grid of 100x100 cells. Restaurant and customer locations
are cell centers (for example 150, 250). Streets are the lines whose
coordinate is a multiple of 50, which covers both the cell boundaries
(multiples of 100) and the cell-center lines through restaurants and
customers. All planned movement is axis-aligned (horizontal or vertical),
and the planner prefers routes whose segments run along streets.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
STREET_STEP = 50


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the valid map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def cell_index(x: int, y: int) -> Point:
    """Return the grid cell index ``(grid_x, grid_y)`` containing a point.

    Coordinates equal to 800 are assigned to the last cell (index 7).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        Tuple of grid indices, each in ``[0, 7]``.
    """
    gx = min(clamp_coordinate(x) // CELL_SIZE, GRID_SIZE - 1)
    gy = min(clamp_coordinate(y) // CELL_SIZE, GRID_SIZE - 1)
    return gx, gy


def to_cell_center(x: int, y: int) -> Point:
    """Convert a coordinate to the center point of its grid cell.

    Uses ``center = (grid // 100) * 100 + 50`` for each axis.

    Args:
        x: X coordinate in range 0-800.
        y: Y coordinate in range 0-800.

    Returns:
        ``(center_x, center_y)``.
    """
    gx, gy = cell_index(x, y)
    return gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE + CELL_SIZE // 2


def is_street_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street line.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when x or y is aligned with a street line.
    """
    return x % STREET_STEP == 0 or y % STREET_STEP == 0


def _is_street_segment(a: Point, b: Point) -> bool:
    """Return True if an axis-aligned segment runs along a street line."""
    if a[0] == b[0]:
        return a[0] % STREET_STEP == 0
    if a[1] == b[1]:
        return a[1] % STREET_STEP == 0
    return False


class PathPlanner:
    """Computes axis-aligned routes between two map points.

    Special cases handled:
        * Start and target already equal: empty route.
        * Target directly above/below/left/right of the start: a single
          straight segment.
        * General case: two segments joined by a right-angle corner. The
          corner that places more of the segments on streets is chosen,
          with horizontal-first as the deterministic tie-breaker. This keeps
          routes deterministic, which avoids oscillation between riders.
    """

    @staticmethod
    def plan(start: Sequence[int], target: Sequence[int]) -> List[Point]:
        """Plan a route from ``start`` to ``target``.

        Args:
            start: Current position ``(x, y)``.
            target: Destination ``(x, y)``.

        Returns:
            List of waypoints to visit in order. The start point is not
            included; the target is always the last waypoint when the route
            is non-empty.
        """
        s = (int(start[0]), int(start[1]))
        t = (int(target[0]), int(target[1]))
        if s == t:
            return []
        if s[0] == t[0] or s[1] == t[1]:
            return [t]

        corner_h = (t[0], s[1])
        corner_v = (s[0], t[1])
        score_h = _is_street_segment(s, corner_h) + _is_street_segment(corner_h, t)
        score_v = _is_street_segment(s, corner_v) + _is_street_segment(corner_v, t)
        corner = corner_h if score_h >= score_v else corner_v
        return [corner, t]

    @staticmethod
    def path_length(start: Sequence[int], waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            start: Starting position.
            waypoints: Route waypoints (axis-aligned segments).

        Returns:
            Sum of segment lengths in map units.
        """
        total = 0
        current = (int(start[0]), int(start[1]))
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = (point[0], point[1])
        return total
