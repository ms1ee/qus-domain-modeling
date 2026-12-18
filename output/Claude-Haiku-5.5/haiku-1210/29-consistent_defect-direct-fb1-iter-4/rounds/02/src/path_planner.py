"""Grid-based path planning on the street network.

The city is an 800x800 unit map split into 8x8 cells of 100x100 units.
Streets run along the grid lines, i.e. points whose x or y coordinate is a
multiple of 100. Every intersection (multiples of 100 on both axes) is a graph
node and every street segment between two adjacent nodes is an edge.

Restaurant and customer locations are snapped to the top-left corner of their
grid cell, so they always lie on a node of the street network.
"""

from collections import deque
from typing import Dict, Iterable, List, Optional, Set, Tuple

Point = Tuple[int, int]

CELL_SIZE = 100
MAP_SIZE = 800
NEIGHBOR_STEPS = (
    (CELL_SIZE, 0),
    (-CELL_SIZE, 0),
    (0, CELL_SIZE),
    (0, -CELL_SIZE),
)


class PathPlanner:
    """Pathfinding logic for riders moving along streets.

    All methods are stateless; the class groups the grid algorithm, the
    special-case helpers and the coordinate snapping rules in one place.
    """

    @staticmethod
    def snap_to_node(value: int) -> int:
        """Convert a raw coordinate to the top-left corner of its grid cell.

        Values are clamped to the map range first, so 800 stays on the
        right-hand edge of the map.

        Args:
            value: Raw coordinate value.

        Returns:
            The nearest lower multiple of 100 inside the map.
        """
        clamped = min(max(int(value), 0), MAP_SIZE)
        return (clamped // CELL_SIZE) * CELL_SIZE

    @staticmethod
    def is_node(point: Point) -> bool:
        """Return True if ``point`` is an intersection on the street network.

        Args:
            point: ``(x, y)`` tuple.

        Returns:
            True when both coordinates are multiples of 100 inside the map.
        """
        x, y = point
        return (
            0 <= x <= MAP_SIZE
            and 0 <= y <= MAP_SIZE
            and x % CELL_SIZE == 0
            and y % CELL_SIZE == 0
        )

    @staticmethod
    def is_special_case(start: Point, goal: Point) -> bool:
        """Return True when start and goal share a street line.

        This covers the case where the rider is directly above or below the
        target (same x) or directly left or right of it (same y). In these
        cases the rider follows a straight street segment.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            True for an aligned, non-identical pair of points.
        """
        if start == goal:
            return False
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            ``|ax - bx| + |ay - by|``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def path_length(cls, path: List[Point]) -> int:
        """Return the total street length of a node path.

        Args:
            path: Ordered list of adjacent nodes.

        Returns:
            Sum of Manhattan distances between consecutive nodes.
        """
        return sum(cls.manhattan(path[i], path[i + 1]) for i in range(len(path) - 1))

    @classmethod
    def find_path(
        cls,
        start: Point,
        goal: Point,
        avoid: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Find a street path from ``start`` to ``goal``.

        Special case: when the two points are aligned, the straight street
        segment is preferred. Otherwise a breadth-first search over the street
        graph finds a shortest right-angle path. Nodes listed in ``avoid``
        (for example, positions of other busy riders) are avoided when
        possible to reduce path conflicts; if that is impossible the search
        falls back to the unrestricted graph, so the planner never deadlocks.

        Args:
            start: Starting node.
            goal: Target node.
            avoid: Optional collection of nodes to avoid.

        Returns:
            List of nodes starting with ``start`` and ending with ``goal``.

        Raises:
            ValueError: If either point is not a street intersection.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not cls.is_node(start) or not cls.is_node(goal):
            raise ValueError(f"path endpoints must be street intersections: {start} -> {goal}")
        if start == goal:
            return [start]

        avoid_set: Set[Point] = set(avoid or ()) - {start, goal}

        if cls.is_special_case(start, goal):
            line = cls._straight_line(start, goal)
            if not any(node in avoid_set for node in line[1:-1]):
                return line

        path = cls._bfs(start, goal, avoid_set)
        if path is None:
            path = cls._bfs(start, goal, set())
        if path is None:
            raise ValueError(f"no path found from {start} to {goal}")
        return path

    @staticmethod
    def _straight_line(start: Point, goal: Point) -> List[Point]:
        """Return every node on the straight street between two aligned points.

        Args:
            start: Starting node, aligned with ``goal``.
            goal: Target node, aligned with ``start``.

        Returns:
            Node list from ``start`` to ``goal`` inclusive.
        """
        sx, sy = start
        gx, gy = goal
        path = [start]
        if sx == gx:
            step = CELL_SIZE if gy > sy else -CELL_SIZE
            y = sy
            while y != gy:
                y += step
                path.append((sx, y))
        else:
            step = CELL_SIZE if gx > sx else -CELL_SIZE
            x = sx
            while x != gx:
                x += step
                path.append((x, sy))
        return path

    @staticmethod
    def _bfs(start: Point, goal: Point, avoid: Set[Point]) -> Optional[List[Point]]:
        """Breadth-first search over street intersections.

        Args:
            start: Starting node.
            goal: Target node.
            avoid: Nodes that may not be entered (the goal is always allowed).

        Returns:
            Shortest node path, or None when no path exists.
        """
        parents: Dict[Point, Optional[Point]] = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                path: List[Point] = []
                node: Optional[Point] = goal
                while node is not None:
                    path.append(node)
                    node = parents[node]
                path.reverse()
                return path
            for dx, dy in NEIGHBOR_STEPS:
                nxt = (current[0] + dx, current[1] + dy)
                if not PathPlanner.is_node(nxt) or nxt in parents:
                    continue
                if nxt in avoid and nxt != goal:
                    continue
                parents[nxt] = current
                queue.append(nxt)
        return None
