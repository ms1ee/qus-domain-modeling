"""Grid-based path planning with street preference and conflict avoidance.

Routes are travelled along streets (grid lines whose coordinates are
multiples of 100). The planner finds shortest street routes between
intersections with breadth-first search and avoids intersections occupied
by other riders when possible. Special cases:

* Start and goal share an x or y coordinate (directly above, below, left
  or right of the target): a straight line is used.
* Start equals goal: no movement is needed.
"""

import logging
from collections import deque

from grid import MAP_SIZE, CELL_SIZE, snap_to_intersection, manhattan

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans routes on the street grid."""

    def plan(self, start, goal, blocked=None):
        """Compute waypoints from ``start`` to ``goal``.

        Args:
            start: (x, y) current position.
            goal: (x, y) destination.
            blocked: Optional set of intersections to avoid.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start``, ending with
            ``goal``. Empty if already at the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        # Special case: directly above/below/left/right of the target.
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]

        blocked = set(blocked or ())
        src = snap_to_intersection(*start)
        dst = snap_to_intersection(*goal)
        nodes = self._search(src, dst, blocked)
        if nodes is None:
            logger.debug("No conflict-free route from %s to %s; ignoring blocks",
                         start, goal)
            nodes = self._search(src, dst, set())

        waypoints = []
        for point in nodes + [goal]:
            if point == start:
                continue
            if not waypoints or waypoints[-1] != point:
                waypoints.append(point)
        return waypoints

    def route(self, start, stops, blocked=None):
        """Build a continuous polyline visiting ``stops`` in order.

        Args:
            start: (x, y) starting position.
            stops: Ordered list of (x, y) destinations.
            blocked: Optional set of intersections to avoid.

        Returns:
            list[tuple[int, int]]: Polyline starting with ``start``.
        """
        points = [(int(start[0]), int(start[1]))]
        current = points[0]
        for stop in stops:
            points.extend(self.plan(current, stop, blocked))
            current = (int(stop[0]), int(stop[1]))
        return points

    @staticmethod
    def path_length(points):
        """Return the total Manhattan length of a polyline."""
        return sum(manhattan(a, b) for a, b in zip(points, points[1:]))

    @staticmethod
    def occupied_nodes(riders, exclude=None):
        """Return the set of intersections occupied by riders.

        Args:
            riders: Iterable of Rider objects.
            exclude: Rider to ignore (usually the one planning).
        """
        return {
            snap_to_intersection(r.x, r.y)
            for r in riders
            if r is not exclude
        }

    def _search(self, src, dst, blocked):
        """Breadth-first search over street intersections.

        Returns:
            list of intersections from ``src`` to ``dst`` inclusive, or None.
        """
        if src == dst:
            return [src]
        blocked = set(blocked)
        blocked.discard(src)
        blocked.discard(dst)

        parent = {src: None}
        queue = deque([src])
        while queue:
            current = queue.popleft()
            if current == dst:
                break
            for nxt in self._neighbors(current):
                if nxt in parent or nxt in blocked:
                    continue
                parent[nxt] = current
                queue.append(nxt)

        if dst not in parent:
            return None
        path = []
        node = dst
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    @staticmethod
    def _neighbors(node):
        """Yield street intersections adjacent to ``node``."""
        x, y = node
        for dx, dy in ((CELL_SIZE, 0), (-CELL_SIZE, 0), (0, CELL_SIZE), (0, -CELL_SIZE)):
            nx, ny = x + dx, y + dy
            if 0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE:
                yield (nx, ny)
