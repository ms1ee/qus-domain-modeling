"""Grid-based path planning along the street network."""

from collections import deque
import logging

import grid

logger = logging.getLogger("dispatch.path")


class PathPlanner:
    """Computes axis-aligned routes along the 8x8 street grid.

    Routes follow streets: consecutive waypoints share an x or y coordinate.
    A start point that is not on a street first moves to the nearest street
    point, and a start point that is not an intersection first moves to one
    of the two intersections bounding its segment. Straight vertical or
    horizontal trips toward the target are a direct special case.

    Riders do not block each other on the road network, so path conflicts
    cannot create deadlocks.

    Attributes:
        grid_size: Number of cells per side of the map.
        grid: The Grid instance describing the map layout.
    """

    def __init__(self, grid_size=grid.DIMENSION):
        """Create a planner for a grid with ``grid_size`` cells per side."""
        self.grid_size = grid_size
        self.grid = grid.Grid()

    @staticmethod
    def is_direct(start, goal):
        """Return True if start and goal share a vertical or horizontal line.

        This is the "directly above or below" special case: the rider moves
        in a single straight line to the target.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    @staticmethod
    def path_length(points):
        """Return the total Manhattan length of a polyline of points."""
        return sum(
            grid.manhattan(a, b) for a, b in zip(points, points[1:])
        )

    def plan(self, start, goal):
        """Compute a street route from ``start`` to ``goal``.

        Args:
            start: (x, y) point. If it is not on a street, the route first
                moves to the nearest street point.
            goal: (x, y) point, snapped to the nearest street intersection.

        Returns:
            A list of (x, y) waypoints beginning with ``start`` and ending
            with the goal. A single-element list is returned when the two
            points are identical.
        """
        start = (int(start[0]), int(start[1]))
        goal = grid.snap_point(int(goal[0]), int(goal[1]))
        if start == goal:
            return [start]
        if not grid.is_road(*start):
            on_road = self._nearest_road_point(start)
            tail = self.plan(on_road, goal)
            return self._compress([start] + tail)
        if self.is_direct(start, goal):
            return [start, goal]

        best = None
        for entry in self._entry_points(start):
            path = self._bfs(entry, goal)
            total = grid.manhattan(start, entry) + self.path_length(path)
            if best is None or total < best[0]:
                best = (total, entry, path)
        _, entry, path = best
        route = path if entry == start else [start] + path
        return self._compress(route)

    @staticmethod
    def _nearest_road_point(point):
        """Return the closest point on a street by moving one coordinate."""
        x, y = point
        snapped_x = grid.snap_coordinate(x)
        snapped_y = grid.snap_coordinate(y)
        if abs(snapped_x - x) <= abs(snapped_y - y):
            return (snapped_x, y)
        return (x, snapped_y)

    @staticmethod
    def _entry_points(point):
        """Return the intersections from which a route may leave ``point``."""
        x, y = point
        if grid.is_intersection(x, y):
            return [point]
        if y % grid.CELL_SIZE == 0:
            left = (x // grid.CELL_SIZE) * grid.CELL_SIZE
            right = min(left + grid.CELL_SIZE, grid.MAP_SIZE)
            return [(left, y), (right, y)]
        low = (y // grid.CELL_SIZE) * grid.CELL_SIZE
        high = min(low + grid.CELL_SIZE, grid.MAP_SIZE)
        return [(x, low), (x, high)]

    @staticmethod
    def _neighbors(node):
        """Yield the four adjacent intersections of ``node`` inside the map."""
        x, y = node
        step = grid.CELL_SIZE
        for dx, dy in ((step, 0), (0, step), (-step, 0), (0, -step)):
            nx, ny = x + dx, y + dy
            if 0 <= nx <= grid.MAP_SIZE and 0 <= ny <= grid.MAP_SIZE:
                yield (nx, ny)

    def _bfs(self, start, goal):
        """Find a shortest lattice path between two intersections."""
        if start == goal:
            return [start]
        parent = {start: None}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for neighbor in self._neighbors(node):
                if neighbor not in parent:
                    parent[neighbor] = node
                    queue.append(neighbor)
        if goal not in parent:
            raise RuntimeError(f"no street path from {start} to {goal}")
        path = []
        node = goal
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    @staticmethod
    def _compress(points):
        """Remove duplicate and collinear intermediate waypoints."""
        result = []
        for point in points:
            if result and result[-1] == point:
                continue
            if len(result) >= 2:
                a, b = result[-2], result[-1]
                same_x = a[0] == b[0] == point[0]
                same_y = a[1] == b[1] == point[1]
                if same_x or same_y:
                    result[-1] = point
                    continue
            result.append(point)
        return result
