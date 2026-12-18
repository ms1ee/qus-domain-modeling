"""Grid-based path planning for the 800x800 street map.

Intersections (and therefore every legal stop) lie at integer multiples of
the cell size (100 units). Movement is restricted to the grid lines, so all
routes follow streets and make right-angle turns at intersections.
"""

from collections import deque

import config


class PathPlanner:
    """Plans street-following routes on the dispatch grid.

    Attributes:
        map_size: Width and height of the map in units.
        cell: Size of one grid cell in units (also the step length).
    """

    def __init__(self, map_size=config.MAP_SIZE, cell=config.CELL_SIZE):
        """Create a planner for a square map.

        Args:
            map_size: Map side length in units.
            cell: Grid cell side length in units.
        """
        self.map_size = map_size
        self.cell = cell

    def is_node(self, point):
        """Return True if ``point`` is a valid intersection on the map."""
        x, y = point
        return (0 <= x <= self.map_size and 0 <= y <= self.map_size
                and x % self.cell == 0 and y % self.cell == 0)

    def is_road(self, point):
        """Return True if ``point`` lies on a street (grid line)."""
        x, y = point
        return (0 <= x <= self.map_size and 0 <= y <= self.map_size
                and (x % self.cell == 0 or y % self.cell == 0))

    def all_nodes(self):
        """Return every intersection on the map as a list of tuples."""
        steps = range(0, self.map_size + 1, self.cell)
        return [(x, y) for x in steps for y in steps]

    def neighbors(self, point):
        """Yield the four intersections adjacent to ``point``."""
        x, y = point
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            candidate = (x + dx * self.cell, y + dy * self.cell)
            if self.is_node(candidate):
                yield candidate

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def plan(self, start, goal, blocked=None):
        """Find the shortest street route from ``start`` to ``goal``.

        A breadth-first search is used over the intersection graph. Neighbours
        closer to the goal are expanded first, which favours straight streets
        and reduces turns. Blocked intersections are avoided, except that the
        goal itself is always reachable.

        Args:
            start: Starting intersection (x, y).
            goal: Destination intersection (x, y).
            blocked: Optional collection of intersections to avoid.

        Returns:
            list[tuple]: Points after ``start`` up to and including ``goal``.
            An empty list if already there, or None if unreachable.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        blocked_set = set(blocked) if blocked else set()
        blocked_set.discard(goal)
        blocked_set.discard(start)

        parent = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            ordered = sorted(self.neighbors(current),
                             key=lambda p: self.manhattan(p, goal))
            for nxt in ordered:
                if nxt in parent or nxt in blocked_set:
                    continue
                parent[nxt] = current
                if nxt == goal:
                    return self._rebuild(parent, goal)
                queue.append(nxt)
        return None

    @staticmethod
    def _rebuild(parent, goal):
        """Reconstruct the path ending at ``goal`` from the parent map."""
        path = []
        node = goal
        while parent[node] is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    def next_step(self, current, goal, blocked=None):
        """Return the single next intersection on the way to ``goal``.

        Special case: when the rider is directly above, below, left or right
        of the target on the same street, the straight-line step is taken
        immediately if it is not blocked. Otherwise the full route is planned.

        Args:
            current: Current intersection of the rider.
            goal: Target intersection.
            blocked: Optional collection of intersections occupied by others.

        Returns:
            tuple | None: The next intersection, or None if no step is
            currently possible (goal reached or path blocked).
        """
        current = (int(current[0]), int(current[1]))
        goal = (int(goal[0]), int(goal[1]))
        if current == goal:
            return None
        blocked_set = set(blocked) if blocked else set()

        if current[0] == goal[0] or current[1] == goal[1]:
            step_x = self._sign(goal[0] - current[0]) * self.cell
            step_y = self._sign(goal[1] - current[1]) * self.cell
            nxt = (current[0] + step_x, current[1] + step_y)
            if nxt == goal or nxt not in blocked_set:
                return nxt

        path = self.plan(current, goal, blocked_set)
        if not path:
            return None
        return path[0]

    def plan_route(self, start, stops, blocked=None):
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting intersection.
            stops: Ordered list of destination intersections.
            blocked: Optional collection of intersections to avoid.

        Returns:
            list[tuple]: All intersections visited after ``start``. Segments
            that cannot be planned are skipped.
        """
        route = []
        current = start
        for stop in stops:
            segment = self.plan(current, stop, blocked)
            if segment is None:
                continue
            route.extend(segment)
            current = stop
        return route

    def distance(self, a, b):
        """Return the street distance in units between two intersections.

        Falls back to Manhattan distance if no route exists.
        """
        path = self.plan(a, b)
        if path is None:
            return self.manhattan(a, b)
        return len(path) * self.cell

    @staticmethod
    def _sign(value):
        """Return -1, 0 or 1 according to the sign of ``value``."""
        if value > 0:
            return 1
        if value < 0:
            return -1
        return 0
