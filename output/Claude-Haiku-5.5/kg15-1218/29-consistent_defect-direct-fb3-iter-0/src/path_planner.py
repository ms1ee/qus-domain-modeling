"""Grid-based path planning for the food delivery simulator.

The map is 800x800 units divided into an 8x8 grid of 100x100 cells.
Streets run along grid lines, i.e. coordinates that are multiples of 100.
Restaurant and customer locations are converted to the centre of their grid
cell (``center = (x // 100) * 100 + 50``). Routes run along streets, with
right-angle turns and straight-line movement, and end at the target location.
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


def cell_center(x, y):
    """Return the centre point of the grid cell containing ``(x, y)``.

    Uses ``center = (x // 100) * 100 + 50`` per axis. Input is clamped to the
    map first, so 800 maps to the last cell centre (750).

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        tuple[int, int]: The cell centre.
    """
    gx = min(clamp_map(x), MAP_SIZE - 1)
    gy = min(clamp_map(y), MAP_SIZE - 1)
    return ((gx // CELL_SIZE) * CELL_SIZE + 50, (gy // CELL_SIZE) * CELL_SIZE + 50)


def snap_to_grid(x, y):
    """Convert input coordinates to the centre of their grid cell.

    Example: ``(250, 990)`` becomes ``(250, 950)``.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        tuple[int, int]: The cell-centre ``(x, y)`` position.
    """
    return cell_center(x, y)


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
    """Plans street-following routes between two points.

    Two candidate L-shaped routes are considered (horizontal-first and
    vertical-first). Straight routes are a special case where one of the
    two candidates degenerates into a single segment. When other riders
    occupy points on a candidate, the route with fewer conflicts is chosen.
    """

    def plan(self, start, goal, occupied=None):
        """Compute the list of waypoints from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination.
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
        """Return waypoints along an axis-aligned segment.

        Intermediate points are the grid lines crossed on the way. The end
        point ``b`` is always included, even when it is not on a grid line.

        Args:
            a: Segment start point (excluded from the result).
            b: Segment end point (included in the result).

        Returns:
            list[tuple[int, int]]: Waypoints between ``a`` and ``b``.

        Raises:
            ValueError: If the segment is not axis-aligned.
        """
        if a == b:
            return []
        if a[1] == b[1]:
            axis = 0
        elif a[0] == b[0]:
            axis = 1
        else:
            raise ValueError(f"segment {a} -> {b} is not axis-aligned")

        def point(value):
            return (value, a[1]) if axis == 0 else (a[0], value)

        start = a[axis]
        end = b[axis]
        points = []
        current = start
        while current != end:
            if end > current:
                next_line = (current // CELL_SIZE + 1) * CELL_SIZE
                nxt = min(next_line, end)
            else:
                if current % CELL_SIZE == 0:
                    next_line = current - CELL_SIZE
                else:
                    next_line = (current // CELL_SIZE) * CELL_SIZE
                nxt = max(next_line, end)
            points.append(point(nxt))
            current = nxt
        return points
