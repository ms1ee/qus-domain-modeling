"""Grid-based path planning for the food delivery simulator.

The map is 800x800 units divided into an 8x8 grid of 100x100 cells.
Streets run along grid lines, i.e. every coordinate that is a multiple of
100. Restaurant and customer locations are snapped to the top-left corner of
their cell, which always lies on a street intersection. Routes therefore
travel along streets with right-angle turns and straight-line movement.
"""

import logging

logger = logging.getLogger(__name__)

CELL_SIZE = 100
GRID_CELLS = 8
MAP_SIZE = GRID_CELLS * CELL_SIZE  # 800
INPUT_MIN = 0
INPUT_MAX = 1000


def clamp_map(value):
    """Clamp an integer coordinate to the map range ``[0, MAP_SIZE]``.

    Args:
        value: Coordinate value (int or numeric).

    Returns:
        int: The clamped coordinate.
    """
    return max(0, min(int(value), MAP_SIZE))


def snap_to_grid(x, y):
    """Convert input coordinates to the top-left corner of their grid cell.

    Example: ``(250, 990)`` becomes ``(200, 800)``.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        tuple[int, int]: The snapped ``(x, y)`` position.
    """
    gx = clamp_map(x)
    gy = clamp_map(y)
    return ((gx // CELL_SIZE) * CELL_SIZE, (gy // CELL_SIZE) * CELL_SIZE)


def cell_center(x, y):
    """Return the centre point of the grid cell containing ``(x, y)``.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        tuple[int, int]: The cell centre, e.g. ``(250, 250)`` for ``(210, 190)``.
    """
    gx = clamp_map(x)
    gy = clamp_map(y)
    half = CELL_SIZE // 2
    return ((gx // CELL_SIZE) * CELL_SIZE + half, (gy // CELL_SIZE) * CELL_SIZE + half)


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: ``(x, y)`` tuple.
        b: ``(x, y)`` tuple.

    Returns:
        int: ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_on_intersection(x, y):
    """Return True when ``(x, y)`` is a street intersection.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        bool: True if both coordinates are multiples of the cell size.
    """
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def is_on_street(x, y):
    """Return True when a point lies on a street inside the map.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        bool: True when the point is in bounds and on a grid line.
    """
    in_bounds = 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
    return in_bounds and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)


class PathPlanner:
    """Plans street-following routes between two grid points.

    Two candidate L-shaped routes are considered (horizontal-first and
    vertical-first). Straight routes are a special case where one of the
    two candidates degenerates into a single segment. When other riders
    occupy points on a candidate, the route with fewer conflicts is chosen,
    which helps avoid path conflicts between riders.
    """

    def plan(self, start, goal, occupied=None):
        """Compute the list of waypoints from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` starting point (street intersection).
            goal: ``(x, y)`` destination (street intersection).
            occupied: Optional set of ``(x, y)`` points held by other riders.

        Returns:
            list[tuple[int, int]]: Waypoints in travel order. The start point
            is excluded and the goal is included. Empty when already there.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        candidates = [
            self._l_route(start, goal, horizontal_first=True),
            self._l_route(start, goal, horizontal_first=False),
        ]
        if occupied:
            best = min(
                candidates,
                key=lambda route: (sum(1 for p in route if p in occupied), len(route)),
            )
        else:
            best = min(candidates, key=len)
        return best

    def _l_route(self, start, goal, horizontal_first):
        """Build an L-shaped route with one right-angle turn.

        Args:
            start: Starting point.
            goal: Destination point.
            horizontal_first: Travel horizontally before vertically when True.

        Returns:
            list[tuple[int, int]]: Waypoints excluding ``start``.
        """
        sx, sy = start
        gx, gy = goal
        corner = (gx, sy) if horizontal_first else (sx, gy)
        return self._segment(start, corner) + self._segment(corner, goal)

    def _segment(self, a, b):
        """Return street waypoints along an axis-aligned segment.

        Args:
            a: Segment start point (excluded from the result).
            b: Segment end point (included in the result).

        Returns:
            list[tuple[int, int]]: Intersection points between ``a`` and ``b``.

        Raises:
            ValueError: If the segment is not axis-aligned.
        """
        if a == b:
            return []
        if a[1] == b[1]:
            step = CELL_SIZE if b[0] > a[0] else -CELL_SIZE
            return [(x, a[1]) for x in range(a[0] + step, b[0] + step, step)]
        if a[0] == b[0]:
            step = CELL_SIZE if b[1] > a[1] else -CELL_SIZE
            return [(a[0], y) for y in range(a[1] + step, b[1] + step, step)]
        raise ValueError(f"segment {a} -> {b} is not axis-aligned")
