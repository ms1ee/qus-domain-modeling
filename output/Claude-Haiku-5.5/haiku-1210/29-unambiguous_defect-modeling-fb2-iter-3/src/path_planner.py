"""Grid-based path planning for the 800x800 street network.

Streets are the grid lines where the x or y coordinate is a multiple of
the cell size (100). Riders travel only along streets, except for the
short "last mile" legs that connect a restaurant or customer cell centre
(for example (150, 150)) to the nearest street.
"""

from collections import deque
from typing import Deque, Dict, List, Optional, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class GridMap:
    """An 8x8 cell map representing an 800x800 coordinate system.

    Attributes:
        size: Map width/height in units (800).
        cell_size: Width/height of one cell in units (100).
        dim: Number of cells per side (8).
    """

    def __init__(self, size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            size: Map size in units.
            cell_size: Cell size in units.
        """
        self.size = size
        self.cell_size = cell_size
        self.dim = size // cell_size

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True when ``(x, y)`` lies inside the map (inclusive)."""
        return 0 <= x <= self.size and 0 <= y <= self.size

    def is_street(self, x: int, y: int) -> bool:
        """Return True when ``(x, y)`` lies on a street (grid line).

        A point is a street point when it is inside the map and either its
        x or its y coordinate is a multiple of the cell size.
        """
        if not self.in_bounds(x, y):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def cell_center(self, value: int) -> int:
        """Map a raw coordinate to the centre of its cell.

        Implements ``center = (value // 100) * 100 + 50`` with the cell index
        clamped to the 8x8 grid, so 800 maps to the last cell centre (750).

        Args:
            value: Raw coordinate in the range 0-800.

        Returns:
            The coordinate of the cell centre along this axis.
        """
        index = value // self.cell_size
        index = max(0, min(self.dim - 1, index))
        return index * self.cell_size + self.cell_size // 2


GRID = GridMap()


def to_cell_center(value: int) -> int:
    """Convert a raw 0-800 coordinate to the centre of its grid cell."""
    return GRID.cell_center(value)


class PathPlanner:
    """Plans unit-step routes that prefer streets.

    The planner finds the cheapest combination of street access points for
    the start and goal, then runs a breadth-first search over the street
    graph. Straight-line movement and right-angle turns are both produced
    by the unit-step expansion.

    Attributes:
        grid_map: The map used for street checks.
        route: The most recently planned route (list of points).
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner.

        Args:
            grid_map: Optional map; defaults to the shared 8x8 map.
        """
        self.grid_map = grid_map or GRID
        self.route: List[Point] = []

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        The returned list excludes ``start`` and includes ``goal`` as its
        last element. Every consecutive pair differs by one unit along x or
        y.

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.

        Returns:
            Ordered list of unit-step points from start to goal.

        Raises:
            ValueError: If no route can be found.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            self.route = []
            return []

        starts = self._access_points(start)
        goals = self._access_points(goal)
        if not starts or not goals:
            raise ValueError(f"no street access between {start} and {goal}")

        best = None
        for s_pt, s_leg in starts:
            for g_pt, g_leg in goals:
                cost = len(s_leg) + len(g_leg) + manhattan(s_pt, g_pt)
                if best is None or cost < best[0]:
                    best = (cost, s_pt, s_leg, g_pt, g_leg)

        _, s_pt, s_leg, g_pt, g_leg = best
        street = self._bfs(s_pt, g_pt)
        if street is None:
            raise ValueError(f"no street route between {start} and {goal}")

        tail = (list(reversed(g_leg[:-1])) + [goal]) if g_leg else []
        route = list(s_leg) + street[1:] + tail
        self.route = route
        return route

    def _access_points(self, point: Point) -> List[Tuple[Point, List[Point]]]:
        """Return street access points reachable from ``point``.

        For a point already on a street the result is the point itself with
        an empty leg. Otherwise each of the four axis directions is scanned
        until a street is hit; the leg lists the points from ``point``
        (exclusive) to the street point (inclusive).

        Args:
            point: Position to access the street network from.

        Returns:
            List of ``(street_point, leg)`` tuples.
        """
        gm = self.grid_map
        if gm.is_street(point[0], point[1]):
            return [(point, [])]

        results: List[Tuple[Point, List[Point]]] = []
        for dx, dy in _DIRECTIONS:
            leg: List[Point] = []
            x, y = point
            while True:
                x += dx
                y += dy
                if not gm.in_bounds(x, y):
                    break
                leg.append((x, y))
                if gm.is_street(x, y):
                    results.append(((x, y), leg))
                    break
        return results

    def _bfs(self, src: Point, dst: Point) -> Optional[List[Point]]:
        """Breadth-first search over street points from ``src`` to ``dst``.

        Args:
            src: Start street point.
            dst: Target street point.

        Returns:
            List of street points including both ends, or None if unreachable.
        """
        if src == dst:
            return [src]
        gm = self.grid_map
        prev: Dict[Point, Optional[Point]] = {src: None}
        queue: Deque[Point] = deque([src])
        while queue:
            cur = queue.popleft()
            if cur == dst:
                break
            cx, cy = cur
            for dx, dy in _DIRECTIONS:
                nxt = (cx + dx, cy + dy)
                if nxt in prev or not gm.is_street(nxt[0], nxt[1]):
                    continue
                prev[nxt] = cur
                queue.append(nxt)
        if dst not in prev:
            return None
        path: List[Point] = []
        node: Optional[Point] = dst
        while node is not None:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path
