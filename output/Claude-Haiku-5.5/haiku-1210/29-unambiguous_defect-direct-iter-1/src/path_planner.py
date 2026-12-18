"""Grid-based path planning on the street network of the 8x8 map.

Streets are the grid lines: any point whose x or y coordinate is a multiple
of 100. Cell centres (x and y ending in 50) are restaurant/customer locations
and are reached through one of their four adjacent street points.
"""

from collections import deque
from typing import Dict, Iterator, List, Optional, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
HALF_CELL = 50
GRID_SIZE = 8


def is_on_map(x: int, y: int) -> bool:
    """Return True when the point lies inside the 800x800 map."""
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def is_street(x: int, y: int) -> bool:
    """Return True when the point lies on a street (grid line)."""
    return is_on_map(x, y) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)


def cell_center(x: float, y: float) -> Point:
    """Convert arbitrary input coordinates to the centre of their grid cell.

    Uses ``center = (grid // 100) * 100 + 50``. Out-of-range values are
    clamped to the map boundary first.

    Args:
        x: Input x coordinate.
        y: Input y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    cx = min(max(int(x), 0), MAP_SIZE - 1)
    cy = min(max(int(y), 0), MAP_SIZE - 1)
    return ((cx // CELL_SIZE) * CELL_SIZE + HALF_CELL,
            (cy // CELL_SIZE) * CELL_SIZE + HALF_CELL)


def access_points(center: Point) -> List[Point]:
    """Return the street points adjacent to a cell centre.

    Args:
        center: Cell centre ``(x, y)``.

    Returns:
        List of valid street points touching the cell.
    """
    cx, cy = center
    candidates = [
        (cx, cy - HALF_CELL),
        (cx, cy + HALF_CELL),
        (cx - HALF_CELL, cy),
        (cx + HALF_CELL, cy),
    ]
    return [p for p in candidates if is_street(*p)]


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def spawn_points() -> List[Point]:
    """Return all street intersections, used as rider starting roads."""
    return [(i * CELL_SIZE, j * CELL_SIZE)
            for i in range(GRID_SIZE + 1) for j in range(GRID_SIZE + 1)]


def _street_neighbors(point: Point) -> Iterator[Point]:
    """Yield the street points directly adjacent to ``point``."""
    x, y = point
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nxt = (x + dx, y + dy)
        if is_street(*nxt):
            yield nxt


def _straight_path(start: Point, goal: Point) -> Optional[List[Point]]:
    """Return a straight street-only path if start and goal are aligned.

    This covers the special case of a target directly above or below (or to
    the left or right of) the rider.

    Returns:
        The list of points from start to goal inclusive, or None.
    """
    sx, sy = start
    gx, gy = goal
    if sx != gx and sy != gy:
        return None
    step_x = (gx > sx) - (gx < sx)
    step_y = (gy > sy) - (gy < sy)
    path = [start]
    x, y = sx, sy
    while (x, y) != (gx, gy):
        x += step_x
        y += step_y
        if not is_street(x, y):
            return None
        path.append((x, y))
    return path


class PathPlanner:
    """Computes street-following routes on the grid."""

    def find_path(self, start: Point, goals: List[Point]) -> Optional[List[Point]]:
        """Find the shortest street path from ``start`` to any goal point.

        Args:
            start: Starting street point.
            goals: Candidate destination street points.

        Returns:
            Path ``[start, ..., goal]`` (inclusive) or None if unreachable.
        """
        start = (int(start[0]), int(start[1]))
        goal_set = set(goals)
        if not goal_set:
            return None
        if start in goal_set:
            return [start]

        # Special case: target directly above/below/beside on a straight street.
        straight = [p for p in (_straight_path(start, g) for g in goal_set)
                    if p is not None]
        if straight:
            return min(straight, key=len)

        parent: Dict[Point, Optional[Point]] = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in _street_neighbors(current):
                if nxt in parent:
                    continue
                parent[nxt] = current
                if nxt in goal_set:
                    return self._reconstruct(parent, nxt)
                queue.append(nxt)
        return None

    @staticmethod
    def _reconstruct(parent: Dict[Point, Optional[Point]], node: Point) -> List[Point]:
        """Rebuild the path ending at ``node`` from the BFS parent map."""
        path: List[Point] = []
        current: Optional[Point] = node
        while current is not None:
            path.append(current)
            current = parent[current]
        path.reverse()
        return path

    def plan_order_route(self, start: Point, res_center: Point,
                         cus_center: Point) -> Optional[List[Point]]:
        """Plan the continuous route start -> restaurant -> customer.

        The pickup point is chosen as the nearest reachable restaurant access
        point, and the delivery leg starts from that point (multi-destination
        path optimisation).

        Returns:
            Full list of street points, or None when no route exists.
        """
        pickup = self.find_path(start, access_points(res_center))
        if pickup is None:
            return None
        delivery = self.find_path(pickup[-1], access_points(cus_center))
        if delivery is None:
            return None
        return pickup + delivery[1:]

    @staticmethod
    def path_length(path: Optional[List[Point]]) -> int:
        """Return the number of unit steps in ``path``."""
        if not path:
            return 0
        return len(path) - 1
