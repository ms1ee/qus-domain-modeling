"""Grid-based path planning for riders on the street network.

The city is an 800x800 unit map divided into 8x8 cells of 100x100 units.
Streets run along the grid lines (x or y is a multiple of 100). Restaurants
and customers sit on street intersections (both coordinates are multiples of
100). Riders move one unit per step along streets, so every planned route is
a list of integer points that all lie on the street network.
"""

from collections import deque
from typing import Deque, Iterator, List, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8 cells per axis
NODE_COORDS = tuple(range(0, MAP_SIZE + 1, CELL_SIZE))


def in_bounds(point: Point) -> bool:
    """Return True when the point lies inside the map."""
    x, y = point
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def is_intersection(point: Point) -> bool:
    """Return True when the point is a street intersection (node)."""
    x, y = point
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0 and in_bounds(point)


def is_road(point: Point) -> bool:
    """Return True when the point lies on a street (grid line)."""
    x, y = point
    return in_bounds(point) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _access_nodes(point: Point) -> List[Point]:
    """Return the intersections a road point can reach directly along its street."""
    x, y = point
    if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
        return [point]
    if y % CELL_SIZE == 0:
        left = (x // CELL_SIZE) * CELL_SIZE
        return [(left, y), (left + CELL_SIZE, y)]
    bottom = (y // CELL_SIZE) * CELL_SIZE
    return [(x, bottom), (x, bottom + CELL_SIZE)]


def _straight(a: Point, b: Point) -> List[Point]:
    """Return unit steps from ``a`` to ``b`` (excluding ``a``, including ``b``).

    Both points must share an x or y coordinate.

    Raises:
        ValueError: If the points are not collinear on an axis.
    """
    if a == b:
        return []
    x1, y1 = a
    x2, y2 = b
    if y1 == y2:
        step = 1 if x2 > x1 else -1
        return [(x, y1) for x in range(x1 + step, x2 + step, step)]
    if x1 == x2:
        step = 1 if y2 > y1 else -1
        return [(x1, y) for y in range(y1 + step, y2 + step, step)]
    raise ValueError(f"Points {a} and {b} are not on a common street")


class PathPlanner:
    """Plan street-following routes on the 8x8 cell grid.

    Routes prefer streets: they are composed of straight street segments
    joined at intersections, with right-angle turns only at intersections.
    """

    @staticmethod
    def road_nodes() -> List[Point]:
        """Return all street intersections (9x9 nodes for an 8x8 grid)."""
        return [(x, y) for x in NODE_COORDS for y in NODE_COORDS]

    @staticmethod
    def _neighbors(node: Point) -> Iterator[Point]:
        """Yield the intersections adjacent to ``node`` along a street."""
        x, y = node
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx = x + dx * CELL_SIZE
            ny = y + dy * CELL_SIZE
            if 0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE:
                yield (nx, ny)

    def _node_path(self, src: Point, dst: Point) -> List[Point]:
        """Breadth-first search over intersections; returns nodes src..dst."""
        if src == dst:
            return [src]
        prev = {src: None}
        queue: Deque[Point] = deque([src])
        while queue:
            current = queue.popleft()
            if current == dst:
                break
            for nb in self._neighbors(current):
                if nb not in prev:
                    prev[nb] = current
                    queue.append(nb)
        path: List[Point] = []
        node = dst
        while node is not None:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        Args:
            start: Current road point (x, y).
            goal: Destination road point (x, y).

        Returns:
            List of unit-step integer points along the route, excluding the
            start point and including the goal. Empty if already there.

        Raises:
            ValueError: If either point is not on a street.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        for point in (start, goal):
            if not is_road(point):
                raise ValueError(f"Point {point} is not on a street")
        if start == goal:
            return []

        # Same street with no turn: the straight segment is optimal.
        same_row = start[1] == goal[1] and start[1] % CELL_SIZE == 0
        same_col = start[0] == goal[0] and start[0] % CELL_SIZE == 0
        if same_row or same_col:
            return _straight(start, goal)

        best_len = None
        best = None
        for a in _access_nodes(start):
            for b in _access_nodes(goal):
                nodes = self._node_path(a, b)
                length = (
                    manhattan(start, a)
                    + (len(nodes) - 1) * CELL_SIZE
                    + manhattan(b, goal)
                )
                if best_len is None or length < best_len:
                    best_len = length
                    best = (a, b, nodes)

        a, b, nodes = best
        points = _straight(start, a)
        for n1, n2 in zip(nodes, nodes[1:]):
            points.extend(_straight(n1, n2))
        points.extend(_straight(b, goal))
        return points

    def distance(self, start: Point, goal: Point) -> int:
        """Return the length in units of the planned street route."""
        return len(self.plan(start, goal))
