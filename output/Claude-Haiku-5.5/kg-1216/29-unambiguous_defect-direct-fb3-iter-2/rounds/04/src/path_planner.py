"""Grid-based path planning along the 8x8 street network.

Streets are the grid lines where x or y is a multiple of CELL_SIZE.
Riders are initialised on interior road points that are not restaurant
locations. Routes are computed with a breadth-first search over street
points, so riders always move along streets. A target inside a block (for
example a grid cell center) is reached by entering the block from its
adjacent street as the final step.
"""

from collections import deque

import config


class PathPlanner:
    """Plans routes along the street grid."""

    @staticmethod
    def is_road(x, y):
        """Return True if the point lies on a street inside the map.

        Args:
            x: X coordinate (integer, 0..MAP_SIZE).
            y: Y coordinate (integer, 0..MAP_SIZE).

        Returns:
            True when the point is on a street, otherwise False.
        """
        if not (0 <= x <= config.MAP_SIZE and 0 <= y <= config.MAP_SIZE):
            return False
        return x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0

    @staticmethod
    def intersections():
        """Return all street intersections (points at integer hundreds).

        Returns:
            List of (x, y) tuples, 81 points for an 8x8 grid.
        """
        step = config.CELL_SIZE
        count = config.GRID_SIZE + 1
        return [(gx * step, gy * step) for gx in range(count)
                for gy in range(count)]

    @staticmethod
    def road_points():
        """Return interior road points that are not restaurant locations.

        Mid-block points on the vertical streets (x multiple of 100, y offset
        by half a cell) and on the horizontal streets (y multiple of 100,
        x offset by half a cell). Edge streets at 0 and 800 are excluded so
        that riders start strictly inside the map.

        Returns:
            List of (x, y) tuples, all strictly inside (0, MAP_SIZE).
        """
        step = config.CELL_SIZE
        half = step // 2
        points = []
        for gx in range(1, config.GRID_SIZE):
            for gy in range(config.GRID_SIZE):
                points.append((gx * step, gy * step + half))
        for gx in range(config.GRID_SIZE):
            for gy in range(1, config.GRID_SIZE):
                points.append((gx * step + half, gy * step))
        return points

    @classmethod
    def spawn_point(cls, rider_id):
        """Return a deterministic starting point on a road for a rider.

        Args:
            rider_id: Unique rider identifier.

        Returns:
            (x, y) tuple of a road point.
        """
        points = cls.road_points()
        return points[(rider_id * 37) % len(points)]

    @staticmethod
    def manhattan_distance(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: (x, y) tuple.
            b: (x, y) tuple.

        Returns:
            Integer Manhattan distance.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def plan_route(cls, start, goal):
        """Compute the shortest unit-step route along streets.

        Only street points are traversable, except the start and the goal.
        Movement is strictly horizontal or vertical.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.

        Returns:
            List of (x, y) points including both endpoints. If the goal cannot
            be reached, the list contains only the start point.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return [start]
        max_coord = config.MAP_SIZE
        parent = {start: None}
        queue = deque([start])
        found = False
        while queue:
            cur = queue.popleft()
            if cur == goal:
                found = True
                break
            cx, cy = cur
            for nx, ny in ((cx + 1, cy), (cx - 1, cy),
                           (cx, cy + 1), (cx, cy - 1)):
                nb = (nx, ny)
                if nb in parent:
                    continue
                if not (0 <= nx <= max_coord and 0 <= ny <= max_coord):
                    continue
                if nb != goal and not cls.is_road(nx, ny):
                    continue
                parent[nb] = cur
                queue.append(nb)
        if not found:
            return [start]
        path = []
        node = goal
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path
