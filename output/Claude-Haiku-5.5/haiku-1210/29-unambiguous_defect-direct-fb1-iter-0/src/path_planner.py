"""Grid-based path planning for riders.

The map is modelled as a lattice of points spaced 50 units apart. Points
whose x or y coordinate is a multiple of 100 lie on streets and are the only
points riders may traverse. Restaurant and customer locations are cell
centers (coordinates of the form 100k + 50); they are reachable from their
four neighbouring street points but are never used as intermediate nodes.

Movement is restricted to horizontal and vertical steps, so every route is a
sequence of right-angle turns and straight segments. Riders do not block one
another, so the planner cannot produce deadlocks; route selection is
deterministic, which keeps concurrent riders from oscillating.
"""

from collections import deque
from itertools import permutations

from constants import CELL_SIZE, LATTICE_STEP, MAP_SIZE

DIRECTIONS = ((0, 1), (0, -1), (-1, 0), (1, 0))
EXHAUSTIVE_STOP_LIMIT = 6


class PathPlanner:
    """Computes street-following routes on the 8x8 grid."""

    @staticmethod
    def is_street(x, y):
        """Return True when the point lies on a street (a grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_location(x, y):
        """Return True when the point is a restaurant/customer cell center."""
        half = CELL_SIZE // 2
        return x % CELL_SIZE == half and y % CELL_SIZE == half

    @staticmethod
    def snap(value):
        """Snap a scalar coordinate to the nearest lattice value in range."""
        snapped = int(round(value / LATTICE_STEP)) * LATTICE_STEP
        return max(0, min(MAP_SIZE, snapped))

    @staticmethod
    def snap_point(point):
        """Snap an (x, y) point to the nearest lattice point."""
        return (PathPlanner.snap(point[0]), PathPlanner.snap(point[1]))

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def plan(self, start, goal):
        """Return a street-following path from start to goal.

        A breadth-first search over street points gives the shortest route.
        If the search cannot reach the goal, an L-shaped route along the
        lattice is returned so the rider still travels to the target.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.

        Returns:
            List of lattice points after ``start`` ending with ``goal``.
            An empty list means the start and goal coincide.
        """
        origin = self.snap_point(start)
        target = self.snap_point(goal)
        if origin == target:
            return []

        parents = {origin: None}
        queue = deque([origin])
        while queue:
            current = queue.popleft()
            if current == target:
                break
            for dx, dy in DIRECTIONS:
                nxt = (current[0] + dx * LATTICE_STEP,
                       current[1] + dy * LATTICE_STEP)
                if not (0 <= nxt[0] <= MAP_SIZE and 0 <= nxt[1] <= MAP_SIZE):
                    continue
                if nxt in parents:
                    continue
                if nxt != target and not self.is_street(nxt[0], nxt[1]):
                    continue
                parents[nxt] = current
                queue.append(nxt)

        if target in parents:
            path = []
            node = target
            while node != origin:
                path.append(node)
                node = parents[node]
            path.reverse()
            return path

        return self._fallback_route(origin, target)

    def _fallback_route(self, origin, target):
        """Return an L-shaped lattice route (horizontal first, then vertical)."""
        path = []
        x, y = origin
        step_x = LATTICE_STEP if target[0] > x else -LATTICE_STEP
        while x != target[0]:
            x += step_x
            path.append((x, y))
        step_y = LATTICE_STEP if target[1] > y else -LATTICE_STEP
        while y != target[1]:
            y += step_y
            path.append((x, y))
        return path

    def path_length(self, start, goal):
        """Return the travelled distance (Manhattan sum) along the route.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.

        Returns:
            Total distance in map units.
        """
        return self.route_length([start, goal])

    def route_length(self, points):
        """Return the total Manhattan length of a polyline of points.

        Args:
            points: Sequence of (x, y) points.

        Returns:
            Total distance in map units (0 for fewer than two points).
        """
        total = 0
        for a, b in zip(points, points[1:]):
            total += self.manhattan(self.snap_point(a), self.snap_point(b))
        return total

    def plan_multi(self, start, stops):
        """Plan a route visiting several stops in the best order.

        For up to ``EXHAUSTIVE_STOP_LIMIT`` stops every visiting order is
        evaluated; beyond that a nearest-neighbour heuristic is used.

        Args:
            start: (x, y) starting point.
            stops: Ordered collection of (x, y) destinations.

        Returns:
            Tuple ``(order, path)`` where ``order`` is the list of stop
            indices in visiting order and ``path`` is the concatenated
            lattice route.
        """
        stops = list(stops)
        if not stops:
            return [], []

        if len(stops) <= EXHAUSTIVE_STOP_LIMIT:
            best_total = None
            best_order = None
            for perm in permutations(range(len(stops))):
                current = start
                total = 0
                for idx in perm:
                    total += self.path_length(current, stops[idx])
                    current = stops[idx]
                if best_total is None or total < best_total:
                    best_total = total
                    best_order = list(perm)
            order = best_order
        else:
            order = []
            remaining = list(range(len(stops)))
            current = start
            while remaining:
                nearest = min(
                    remaining,
                    key=lambda i: self.path_length(current, stops[i]),
                )
                order.append(nearest)
                remaining.remove(nearest)
                current = stops[nearest]

        path = []
        current = start
        for idx in order:
            path.extend(self.plan(current, stops[idx]))
            current = stops[idx]
        return order, path
