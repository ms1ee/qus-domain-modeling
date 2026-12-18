"""Grid-based path planning on the street network.

The map is 800x800 units divided into 8x8 cells of 100x100 units. Streets are
the grid lines where x or y is a multiple of 100. The planner works on a
lattice of nodes spaced 50 units apart; only nodes lying on a street are
walkable, so every route follows streets and turns at right angles.
"""

from collections import deque
from functools import lru_cache
from typing import Iterator, List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
NODE_STEP = 50


def is_street(x: int, y: int) -> bool:
    """Return True when the point lies on a street (grid line).

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        True if x or y is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point as (x, y).
        b: Second point as (x, y).

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def snap_to_street(x: int, y: int) -> Point:
    """Move a point onto the nearest street.

    Args:
        x: Horizontal coordinate (clamped to the map).
        y: Vertical coordinate (clamped to the map).

    Returns:
        The nearest point lying on a street.
    """
    x = min(max(int(x), 0), MAP_SIZE)
    y = min(max(int(y), 0), MAP_SIZE)
    if is_street(x, y):
        return (x, y)
    snapped_x = round(x / CELL_SIZE) * CELL_SIZE
    snapped_y = round(y / CELL_SIZE) * CELL_SIZE
    if abs(x - snapped_x) <= abs(y - snapped_y):
        return (snapped_x, y)
    return (x, snapped_y)


def access_point(center_x: int, center_y: int) -> Point:
    """Return the street point a rider uses to reach a cell center.

    The access point is the street on the south edge of the cell, which is
    the closest street reachable from the cell center.

    Args:
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.

    Returns:
        A street point (center_x, center_y - CELL_SIZE // 2) snapped to a street.
    """
    return snap_to_street(center_x, center_y - CELL_SIZE // 2)


def path_length(start: Sequence[int], path: Sequence[Point]) -> int:
    """Return the total Manhattan length of a path starting at ``start``.

    Args:
        start: Starting point.
        path: Ordered waypoints following ``start``.

    Returns:
        Total travelled distance in units.
    """
    total = 0
    current = (start[0], start[1])
    for point in path:
        total += manhattan(current, point)
        current = point
    return total


def _neighbors(node: Point) -> Iterator[Point]:
    """Yield walkable street neighbours of a lattice node.

    Args:
        node: Lattice node as (x, y).

    Yields:
        Adjacent nodes (50 units away) that lie on a street inside the map.
    """
    x, y = node
    for dx, dy in ((NODE_STEP, 0), (-NODE_STEP, 0), (0, NODE_STEP), (0, -NODE_STEP)):
        nx, ny = x + dx, y + dy
        if 0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE and is_street(nx, ny):
            yield (nx, ny)


@lru_cache(maxsize=4096)
def _bfs(start: Point, goal: Point) -> Tuple[Point, ...]:
    """Breadth-first search over the street lattice.

    Args:
        start: Start street node.
        goal: Goal street node.

    Returns:
        Tuple of waypoints after ``start`` up to and including ``goal``.

    Raises:
        ValueError: If the goal cannot be reached.
    """
    if start == goal:
        return ()
    previous = {start: None}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        if current == goal:
            break
        for nxt in _neighbors(current):
            if nxt not in previous:
                previous[nxt] = current
                queue.append(nxt)
    if goal not in previous:
        raise ValueError(f"No street route from {start} to {goal}")
    path: List[Point] = []
    node: Point = goal
    while node != start:
        path.append(node)
        node = previous[node]  # type: ignore[assignment]
    path.reverse()
    return tuple(path)


class PathPlanner:
    """Computes street-following routes on the 8x8 grid.

    Attributes:
        algorithm: Name of the pathfinding algorithm in use.
    """

    algorithm = "bfs-street-grid"

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a route between two points along streets.

        Args:
            start: Starting point (snapped to the nearest street if needed).
            goal: Destination point (snapped to the nearest street if needed).

        Returns:
            List of waypoints after the start, ending at the goal. Empty when
            the start and goal coincide.
        """
        begin = snap_to_street(start[0], start[1])
        end = snap_to_street(goal[0], goal[1])
        return list(_bfs(begin, end))

    def nearest(self, start: Sequence[int], targets: Sequence[Point]) -> int:
        """Return the index of the target closest to ``start``.

        Args:
            start: Reference point.
            targets: Candidate points.

        Returns:
            Index of the closest target (0 when the list has one element).

        Raises:
            ValueError: If ``targets`` is empty.
        """
        if not targets:
            raise ValueError("No targets given")
        return min(range(len(targets)), key=lambda i: manhattan(start, targets[i]))

    @staticmethod
    def turning_points(points: Sequence[Point]) -> List[Point]:
        """Compress a route to the points where its direction changes.

        Args:
            points: Full route waypoints.

        Returns:
            Start, end and every right-angle turn point of the route.
        """
        if len(points) <= 2:
            return list(points)
        result = [points[0]]
        for prev, cur, nxt in zip(points, points[1:], points[2:]):
            if (cur[0] - prev[0], cur[1] - prev[1]) != (nxt[0] - cur[0], nxt[1] - cur[1]):
                result.append(cur)
        result.append(points[-1])
        return result
