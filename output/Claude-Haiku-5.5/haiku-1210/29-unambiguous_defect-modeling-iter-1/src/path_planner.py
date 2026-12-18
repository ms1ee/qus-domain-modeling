"""Grid-based path planning that prioritises movement along streets."""

import random
from collections import deque

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class PathPlanner:
    """Plans routes over the street network of a :class:`grid.Grid`.

    Routes are lists of intersection waypoints. Movement between consecutive
    waypoints is always a straight, axis-aligned street segment, so turns only
    happen at intersections (right-angle turns).
    """

    def __init__(self, grid):
        """Create a planner.

        Args:
            grid: The Grid describing the street network.
        """
        self.grid = grid
        self.step = grid.cell_size

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def node_neighbors(self, node):
        """Return the intersections directly connected to ``node``."""
        x, y = node
        result = []
        for dx, dy in DIRECTIONS:
            candidate = (x + dx * self.step, y + dy * self.step)
            if self.grid.is_node(*candidate):
                result.append(candidate)
        return result

    def node_path(self, start, goal):
        """Find the shortest intersection path using breadth-first search.

        Args:
            start: Starting intersection.
            goal: Target intersection.

        Returns:
            List of intersections from ``start`` to ``goal`` inclusive, or an
            empty list when no path exists.
        """
        if start == goal:
            return [start]
        parent = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in self.node_neighbors(current):
                if neighbor in parent:
                    continue
                parent[neighbor] = current
                if neighbor == goal:
                    path = []
                    node = goal
                    while node is not None:
                        path.append(node)
                        node = parent[node]
                    path.reverse()
                    return path
                queue.append(neighbor)
        return []

    def entry_nodes(self, pos):
        """Return intersections reachable from ``pos`` along its street.

        A point on a street that is not an intersection can leave the street
        only through one of the two bounding intersections.

        Args:
            pos: Point ``(x, y)`` lying on a street.

        Returns:
            List of candidate intersections (empty if ``pos`` is not on a road).
        """
        x, y = pos
        size = self.step
        if self.grid.is_node(x, y):
            return [pos]
        if x % size == 0:
            low = (x, (y // size) * size)
            high = (x, low[1] + size)
        elif y % size == 0:
            low = ((x // size) * size, y)
            high = (low[0] + size, y)
        else:
            return []
        return [node for node in (low, high) if self.grid.is_node(*node)]

    def plan_route(self, start, goal):
        """Plan a route from ``start`` to the intersection ``goal``.

        Args:
            start: Current position ``(x, y)`` on a street.
            goal: Target intersection ``(x, y)``.

        Returns:
            List of waypoints from ``start`` to ``goal`` (``start`` excluded).
            An empty list means the rider is already at ``goal`` or no route
            exists.
        """
        if start == goal:
            return []
        best_route = None
        best_cost = None
        for entry in self.entry_nodes(start):
            path = self.node_path(entry, goal)
            if not path:
                continue
            cost = self.manhattan(start, entry) + (len(path) - 1) * self.step
            if best_cost is None or cost < best_cost:
                best_cost = cost
                prefix = [entry] if entry != start else []
                best_route = prefix + path[1:]
        return best_route or []

    @staticmethod
    def step_toward(x, y, tx, ty, max_steps):
        """Move along the straight segment toward ``(tx, ty)``.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate (must share x or y with the current point).
            ty: Target y coordinate.
            max_steps: Maximum number of units to move.

        Returns:
            Tuple ``(new_x, new_y, moved)`` where ``moved`` is the number of
            units actually travelled.
        """
        if x == tx and y != ty:
            delta = ty - y
            moved = min(abs(delta), max_steps)
            return x, y + (1 if delta > 0 else -1) * moved, moved
        if y == ty and x != tx:
            delta = tx - x
            moved = min(abs(delta), max_steps)
            return x + (1 if delta > 0 else -1) * moved, y, moved
        return x, y, 0

    @staticmethod
    def next_unit_point(x, y, tx, ty):
        """Return the point one unit closer to ``(tx, ty)`` along the street."""
        if x != tx:
            return x + (1 if tx > x else -1), y
        if y != ty:
            return x, y + (1 if ty > y else -1)
        return x, y

    def random_road_point(self, rng=random):
        """Return a random integer point lying on a street.

        Args:
            rng: Random number generator providing ``random``, ``randrange``
                and ``randint``.

        Returns:
            Tuple ``(x, y)`` on a horizontal or vertical street.
        """
        size = self.step
        limit = self.grid.map_size
        if rng.random() < 0.5:
            y = rng.randrange(0, limit + 1, size)
            x = rng.randint(0, limit)
        else:
            x = rng.randrange(0, limit + 1, size)
            y = rng.randint(0, limit)
        return x, y
