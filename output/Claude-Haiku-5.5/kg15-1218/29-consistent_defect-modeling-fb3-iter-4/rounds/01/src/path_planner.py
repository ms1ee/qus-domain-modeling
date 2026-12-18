"""Grid-based path planning for riders.

The city is an 8x8 grid of 100x100 cells, i.e. 9 street lines in each
direction (coordinates 0, 100, ..., 800). Every grid line is a street, so
riders only travel along axis-aligned segments between adjacent intersections.
Restaurants and customers are located on intersections. The planner uses
breadth-first search to find shortest street routes, can avoid intersections
occupied by other riders, and falls back to an unrestricted route when the
restricted search fails (deadlock / conflict resolution).
"""

import logging
from collections import deque

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plan street-aligned routes on the grid.

    Attributes:
        grid_size (int): Number of cells per axis (8).
        cell_size (int): Size of one cell in map units (100).
        map_size (int): Total map size in units (800).
    """

    DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    def __init__(self, grid_size=8, cell_size=100):
        """Create a planner for a ``grid_size`` x ``grid_size`` cell map.

        Args:
            grid_size (int): Number of cells per axis.
            cell_size (int): Cell size in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_node(self, point):
        """Return True if ``point`` is an intersection on the street grid."""
        x, y = point
        return (
            0 <= x <= self.map_size
            and 0 <= y <= self.map_size
            and x % self.cell_size == 0
            and y % self.cell_size == 0
        )

    def neighbors(self, node):
        """Yield the intersections directly connected to ``node`` by a street."""
        x, y = node
        for dx, dy in self.DIRECTIONS:
            nx, ny = x + dx * self.cell_size, y + dy * self.cell_size
            if self.is_node((nx, ny)):
                yield (nx, ny)

    def _candidate_starts(self, point):
        """Return the intersections bounding a point lying on a street."""
        x, y = point
        cs = self.cell_size
        xs = {(x // cs) * cs, min(((x + cs - 1) // cs) * cs, self.map_size)}
        ys = {(y // cs) * cs, min(((y + cs - 1) // cs) * cs, self.map_size)}
        return [(ax, ay) for ax in sorted(xs) for ay in sorted(ys)]

    def _bfs(self, sources, goal, blocked):
        """Breadth-first search from several sources to ``goal``.

        Args:
            sources (list): Starting intersections.
            goal (tuple): Destination intersection.
            blocked (set): Intersections that must not be entered.

        Returns:
            list | None: Node sequence from a source to the goal, or None.
        """
        parent = {src: None for src in sources}
        queue = deque(sources)
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for nb in self.neighbors(node):
                if nb in parent:
                    continue
                if nb in blocked and nb != goal:
                    continue
                parent[nb] = node
                queue.append(nb)
        if goal not in parent:
            return None
        path = []
        node = goal
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    def plan_route(self, start, goal, blocked=None):
        """Compute a street route from ``start`` to ``goal``.

        Args:
            start (tuple): Current ``(x, y)`` position of the rider.
            goal (tuple): Destination intersection ``(x, y)``.
            blocked (iterable | None): Intersections occupied by other riders
                that should be avoided when possible.

        Returns:
            tuple[list, bool]: ``(waypoints, fallback)`` where ``waypoints``
            is the ordered list of intersections to visit after ``start``
            (the goal is last) and ``fallback`` is True when the conflict-free
            search failed and the route ignores blocked intersections.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return [], False
        if not self.is_node(goal):
            raise ValueError(f"goal {goal} is not a street intersection")

        blocked_set = set(blocked or ())
        blocked_set.discard(goal)
        sources = [start] if self.is_node(start) else self._candidate_starts(start)

        path = self._bfs(sources, goal, blocked_set)
        fallback = False
        if path is None:
            fallback = True
            path = self._bfs(sources, goal, set())
            logger.warning("Conflict-free route not found from %s to %s", start, goal)
            if path is None:
                logger.error("No route from %s to %s", start, goal)
                return [], True
        if path[0] == start:
            path = path[1:]
        return path, fallback

    @staticmethod
    def is_straight_line(start, goal):
        """Return True when ``goal`` is directly above/below or beside ``start``.

        Such targets are reached by a single straight movement along one street.
        """
        return start[0] == goal[0] or start[1] == goal[1]
