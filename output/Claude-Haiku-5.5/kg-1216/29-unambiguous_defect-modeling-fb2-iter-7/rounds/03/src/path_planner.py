"""Grid-based path planning along the street network.

Streets are the grid lines where the x or y coordinate is a multiple of the
cell size. Movement is only allowed along streets, using straight segments
and right-angle turns at intersections. The planner runs Dijkstra's algorithm
over a graph whose nodes are the road intersections plus the start and goal
points, which keeps the search small on an 8x8 map. A start point that is
not on a street (such as a grid cell center) first takes one access step to
the nearest street point.
"""

import heapq
import logging
import math

from config import CELL_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans street-constrained routes between grid points.

    Attributes:
        algorithm: Name of the algorithm used, for display purposes.
        map_size: Side length of the square map.
        cell_size: Side length of one grid cell.
        intersections: All road intersection points on the grid.
    """

    algorithm = "street-graph-dijkstra"

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a planner for the given map geometry.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.intersections = [
            (x, y)
            for x in range(0, map_size + 1, cell_size)
            for y in range(0, map_size + 1, cell_size)
        ]

    def is_road(self, x, y):
        """Return True if the point lies on a street.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is aligned with a grid line.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_straight(self, a, b):
        """Return True if two points are directly above, below, left or right.

        Args:
            a: First point ``(x, y)``.
            b: Second point ``(x, y)``.

        Returns:
            True when the points share an x or y coordinate.
        """
        return a[0] == b[0] or a[1] == b[1]

    def _linked(self, a, b):
        """Return True if a straight street segment joins two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            True when a and b are aligned on a street.
        """
        if a == b:
            return False
        if a[0] == b[0]:
            return a[0] % self.cell_size == 0
        if a[1] == b[1]:
            return a[1] % self.cell_size == 0
        return False

    def _access_point(self, start):
        """Return the nearest street point reachable by one axis-aligned step.

        Args:
            start: A point that is not on a street.

        Returns:
            The closest street point ``(x, y)`` within the map bounds.
        """
        c = self.cell_size
        ax = int(math.floor(start[0] / c + 0.5)) * c
        ay = int(math.floor(start[1] / c + 0.5)) * c
        ax = max(0, min(self.map_size, ax))
        ay = max(0, min(self.map_size, ay))
        options = [(ax, start[1]), (start[0], ay)]
        return min(options,
                   key=lambda p: abs(p[0] - start[0]) + abs(p[1] - start[1]))

    def plan(self, start, goal):
        """Compute a street-following route from start to goal.

        Args:
            start: Starting point ``(x, y)``; may be off-street, in which
                case one access step to the nearest street is included.
            goal: Destination point ``(x, y)`` lying on a road.

        Returns:
            List of waypoints from the start (exclusive) to the goal
            (inclusive). An empty list means the start is already the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if not self.is_road(*goal):
            logger.warning("Goal off road network: %s", goal)
            return [goal]

        prefix = []
        road_start = start
        if not self.is_road(*start):
            road_start = self._access_point(start)
            prefix = [road_start]
        if road_start == goal:
            return prefix

        nodes = set(self.intersections)
        nodes.add(road_start)
        nodes.add(goal)
        node_list = list(nodes)

        dist = {road_start: 0}
        prev = {}
        visited = set()
        heap = [(0, road_start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node in visited:
                continue
            visited.add(node)
            if node == goal:
                break
            for other in node_list:
                if other in visited or not self._linked(node, other):
                    continue
                new_cost = cost + abs(node[0] - other[0]) + abs(
                    node[1] - other[1])
                if new_cost < dist.get(other, math.inf):
                    dist[other] = new_cost
                    prev[other] = node
                    heapq.heappush(heap, (new_cost, other))

        if goal not in prev:
            logger.warning("No street route found: %s -> %s", road_start,
                           goal)
            return prefix + [goal]

        path = []
        node = goal
        while node != road_start:
            path.append(node)
            node = prev[node]
        path.reverse()
        return prefix + path

    def plan_route(self, start, stops):
        """Plan a continuous route visiting several stops in order.

        Args:
            start: Starting point ``(x, y)``.
            stops: Ordered list of destination points, for example
                ``[restaurant, customer]``.

        Returns:
            Concatenated list of waypoints, excluding the start point.
        """
        full_route = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            leg = self.plan(current, stop)
            full_route.extend(leg)
            current = (int(stop[0]), int(stop[1]))
        return full_route

    @staticmethod
    def route_length(start, points):
        """Return the total Manhattan length of a route.

        Args:
            start: Starting point ``(x, y)``.
            points: Waypoints following the start point.

        Returns:
            Sum of distances between consecutive points.
        """
        total = 0
        current = start
        for point in points:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    @staticmethod
    def estimate_ticks(length, speed):
        """Estimate the number of ticks needed to cover a distance.

        Args:
            length: Distance in units.
            speed: Speed in units per tick.

        Returns:
            Number of ticks, rounded up. Returns 0 if speed is not positive.
        """
        if speed <= 0:
            return 0
        return int(math.ceil(length / speed))
