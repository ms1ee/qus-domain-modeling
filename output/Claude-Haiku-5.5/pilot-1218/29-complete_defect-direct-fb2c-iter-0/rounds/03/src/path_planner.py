"""Grid-based path planning for the 8x8 food delivery map.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Riders travel between cell centers (``cell_center``) along the streets
of the grid, moving one cell at a time in horizontal or vertical directions.
"""

from collections import deque

from config import CELL_SIZE, GRID_SIZE, MAP_SIZE

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def validate_coordinate(value):
    """Validate that a coordinate is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        int: The validated coordinate.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value lies outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def to_cell_index(value):
    """Convert a map coordinate into a grid cell index (0-7).

    Values equal to the map edge (800) are clamped into the last cell.

    Args:
        value (int): Map coordinate.

    Returns:
        int: Cell index along one axis.
    """
    index = value // CELL_SIZE
    return min(max(index, 0), GRID_SIZE - 1)


def cell_center(value):
    """Return the center coordinate of the cell containing ``value``.

    Implements ``center = (grid // 100) * 100 + 50``.

    Args:
        value (int): Map coordinate.

    Returns:
        int: Center coordinate of the containing cell.
    """
    return to_cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(x, y):
    """Convert raw map coordinates to the center point of their cell.

    Args:
        x (int): Map x coordinate.
        y (int): Map y coordinate.

    Returns:
        tuple[int, int]: The cell-center point ``(x, y)``.
    """
    return (cell_center(x), cell_center(y))


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a (tuple[int, int]): First point.
        b (tuple[int, int]): Second point.

    Returns:
        int: Manhattan distance in map units.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_aligned(a, b):
    """Return True if two points share a street line (same x or same y).

    Args:
        a (tuple[int, int]): First point.
        b (tuple[int, int]): Second point.

    Returns:
        bool: True when the points are directly above/below or left/right.
    """
    return a[0] == b[0] or a[1] == b[1]


def path_length(start, path):
    """Compute the total travelled distance along a list of waypoints.

    Args:
        start (tuple[int, int]): Starting point.
        path (list[tuple[int, int]]): Ordered waypoints.

    Returns:
        int: Total Manhattan length of the path in map units.
    """
    total = 0
    current = start
    for point in path:
        total += manhattan(current, point)
        current = point
    return total


class PathPlanner:
    """Breadth-first pathfinder on the cell grid with street preference.

    Neighbours that move toward the goal are explored first, so the planner
    favours straight street segments and produces right-angle turns.
    """

    def __init__(self, grid_size=GRID_SIZE, cell_size=CELL_SIZE):
        """Create a planner for a square grid.

        Args:
            grid_size (int): Number of cells per row and column.
            cell_size (int): Size of one cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size

    def _to_index(self, point):
        """Convert a cell-center point to grid indices ``(col, row)``."""
        return (point[0] // self.cell_size, point[1] // self.cell_size)

    def _to_point(self, index):
        """Convert grid indices ``(col, row)`` to a cell-center point."""
        half = self.cell_size // 2
        return (index[0] * self.cell_size + half, index[1] * self.cell_size + half)

    def _neighbors(self, current, goal):
        """Yield in-bounds neighbours, preferring directions toward the goal."""
        ci, cj = current
        gi, gj = goal
        preferred = []
        if gi != ci:
            preferred.append((1 if gi > ci else -1, 0))
        if gj != cj:
            preferred.append((0, 1 if gj > cj else -1))
        ordered = preferred + [d for d in DIRECTIONS if d not in preferred]
        for di, dj in ordered:
            ni, nj = ci + di, cj + dj
            if 0 <= ni < self.grid_size and 0 <= nj < self.grid_size:
                yield (ni, nj)

    def plan(self, start, goal, blocked=None):
        """Find a street path from ``start`` to ``goal``.

        Args:
            start (tuple[int, int]): Current cell-center point.
            goal (tuple[int, int]): Target cell-center point.
            blocked (iterable[tuple[int, int]] | None): Points that should be
                avoided. The start and goal cells are never blocked.

        Returns:
            list[tuple[int, int]] | None: Waypoints from the cell after
            ``start`` up to and including ``goal``; an empty list if already
            at the goal; None if no path exists.
        """
        if start == goal:
            return []
        start_idx = self._to_index(start)
        goal_idx = self._to_index(goal)
        if start_idx == goal_idx:
            return [goal]

        blocked_idx = set()
        for point in blocked or ():
            idx = self._to_index(point)
            if idx not in (start_idx, goal_idx):
                blocked_idx.add(idx)

        came_from = {start_idx: None}
        queue = deque([start_idx])
        while queue:
            current = queue.popleft()
            if current == goal_idx:
                break
            for nxt in self._neighbors(current, goal_idx):
                if nxt in came_from or nxt in blocked_idx:
                    continue
                came_from[nxt] = current
                queue.append(nxt)

        if goal_idx not in came_from:
            return None

        indices = []
        node = goal_idx
        while node is not None:
            indices.append(node)
            node = came_from[node]
        indices.reverse()
        return [self._to_point(idx) for idx in indices[1:]]

    def plan_multi(self, start, stops, blocked=None):
        """Plan a continuous route through several destinations in order.

        Args:
            start (tuple[int, int]): Starting point.
            stops (list[tuple[int, int]]): Destinations visited in order.
            blocked (iterable | None): Points to avoid on every segment.

        Returns:
            list[tuple[int, int]] | None: Concatenated waypoints, or None if
            any segment cannot be planned.
        """
        full_path = []
        current = start
        for stop in stops:
            segment = self.plan(current, stop, blocked)
            if segment is None:
                return None
            full_path.extend(segment)
            current = stop
        return full_path
