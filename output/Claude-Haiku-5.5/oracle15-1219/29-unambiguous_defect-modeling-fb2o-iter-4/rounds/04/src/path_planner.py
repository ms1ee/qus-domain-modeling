"""Grid-based path planning for riders.

Routes are computed on a lattice whose spacing is half a cell (50 units).
When ``prefer_streets`` is True, only street points are traversable,
except the start and goal points, so routes run along streets and enter a
cell center only at the final step. Directly aligned targets use a straight
line when that line is passable.
"""

import heapq
import math

from grid import Grid


class PathPlanner:
    """Plans axis-aligned routes on the map lattice."""

    def __init__(self, grid=None, prefer_streets=True):
        """Create a planner.

        Args:
            grid: Optional :class:`Grid`. A default 8x8 grid is used if None.
            prefer_streets: If True, only streets (plus start and goal) are
                traversable. If False, every lattice point is traversable.
        """
        self.grid = grid if grid is not None else Grid()
        self.prefer_streets = bool(prefer_streets)
        self.step = self.grid.half_cell

    def snap(self, point):
        """Snap a point to the planner lattice."""
        x, y = point
        return self.grid.snap_to_lattice(int(x), int(y))

    @staticmethod
    def is_aligned_vertically(start, goal):
        """Return True when the goal is directly above or below the start."""
        return start[0] == goal[0] and start[1] != goal[1]

    def plan(self, start, goal, blocked=None):
        """Compute a route from ``start`` to ``goal``.

        Args:
            start: (x, y) start point.
            goal: (x, y) destination point.
            blocked: Optional set of points that must be avoided.

        Returns:
            list[tuple]: Waypoints after ``start`` up to and including
            ``goal``. Returns an empty list when already there or when the
            goal cannot be reached.
        """
        start = self.snap(start)
        goal = self.snap(goal)
        if start == goal:
            return []
        if not self.grid.is_valid(goal[0], goal[1]):
            return []
        if self.is_aligned_vertically(start, goal):
            straight = self._straight_path(start, goal, blocked)
            if straight is not None:
                return straight
        return self._dijkstra(start, goal, blocked)

    def plan_multi(self, start, destinations, blocked=None):
        """Chain routes through several destinations in order.

        Args:
            start: (x, y) starting point.
            destinations: Iterable of (x, y) points visited in order.
            blocked: Optional set of points to avoid.

        Returns:
            list[tuple]: Concatenated waypoints for all legs.
        """
        full_path = []
        current = self.snap(start)
        for destination in destinations:
            target = self.snap(destination)
            leg = self.plan(current, target, blocked)
            full_path.extend(leg)
            current = target
        return full_path

    @staticmethod
    def path_length(start, path):
        """Return the total Manhattan length of a waypoint list in units."""
        total = 0
        previous = start
        for point in path:
            total += abs(point[0] - previous[0]) + abs(point[1] - previous[1])
            previous = point
        return float(total)

    def _straight_path(self, start, goal, blocked):
        """Return a straight vertical route if every point is passable."""
        direction = self.step if goal[1] > start[1] else -self.step
        path = []
        y = start[1] + direction
        while True:
            point = (start[0], y)
            if not self.grid.is_valid(point[0], point[1]):
                return None
            if not self._traversable(point, start, goal, blocked):
                return None
            path.append(point)
            if point == goal:
                return path
            y += direction

    def _dijkstra(self, start, goal, blocked):
        """Find the cheapest route with Dijkstra's algorithm."""
        best = {start: 0}
        previous = {}
        heap = [(0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > best.get(node, math.inf):
                continue
            for neighbor in self._neighbors(node):
                if not self._traversable(neighbor, start, goal, blocked):
                    continue
                new_cost = cost + self._step_cost(node, neighbor)
                if new_cost < best.get(neighbor, math.inf):
                    best[neighbor] = new_cost
                    previous[neighbor] = node
                    heapq.heappush(heap, (new_cost, neighbor))

        if goal not in previous:
            return []

        path = []
        node = goal
        while node != start:
            path.append(node)
            node = previous[node]
        path.reverse()
        return path

    def _neighbors(self, point):
        """Yield the four lattice neighbors of ``point`` inside the map."""
        x, y = point
        step = self.step
        for nx, ny in ((x + step, y), (x - step, y), (x, y + step), (x, y - step)):
            if self.grid.is_valid(nx, ny):
                yield (nx, ny)

    def _traversable(self, point, start, goal, blocked):
        """Return True if a route may pass through ``point``."""
        if point == start or point == goal:
            return True
        if blocked and point in blocked:
            return False
        if self.prefer_streets:
            return self.grid.is_road(point[0], point[1])
        return True

    def _step_cost(self, a, b):
        """Return the cost of moving between two adjacent lattice points.

        Moves that stay on streets cost 1. Moves that leave a street when
        streets are preferred cost 2.
        """
        if self.prefer_streets and not (
            self.grid.is_road(a[0], a[1]) and self.grid.is_road(b[0], b[1])
        ):
            return 2
        return 1
