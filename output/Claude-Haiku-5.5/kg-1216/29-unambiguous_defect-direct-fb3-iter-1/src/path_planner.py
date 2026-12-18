"""Grid-based path planning on the street network.

The city is an 800x800 square divided into 100x100 cells. Streets run along
grid lines (x or y is a multiple of 100). Intersections, where both
coordinates are multiples of 100, are the nodes the planner routes through.
Restaurant and customer locations are intersections.
"""

import heapq
import itertools
import math

import settings


class PathPlanner:
    """Shortest-path planner that only travels along streets.

    Paths are computed with Dijkstra's algorithm on the intersection graph.
    Each block costs one unit, plus ``OCCUPIED_PENALTY`` when the destination
    intersection is currently occupied by another rider. The penalty steers
    routes away from congested intersections, which reduces path conflicts.
    Neighbour expansion order is fixed (east, west, north, south), so results
    are deterministic.
    """

    def __init__(self):
        self.step = settings.INTERSECTION_STEP
        self.size = settings.MAP_SIZE

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: (x, y) tuple.
            b: (x, y) tuple.

        Returns:
            int: |ax - bx| + |ay - by|.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def in_bounds(self, x, y):
        """Return True when the point lies inside the map.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            bool
        """
        return 0 <= x <= self.size and 0 <= y <= self.size

    def is_on_street(self, x, y):
        """Return True when the point lies on a street (a grid line).

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            bool
        """
        return self.in_bounds(x, y) and (x % self.step == 0 or y % self.step == 0)

    def is_intersection(self, x, y):
        """Return True when the point is a street intersection.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            bool
        """
        return self.in_bounds(x, y) and x % self.step == 0 and y % self.step == 0

    def all_intersections(self):
        """Return every intersection on the map.

        Returns:
            list[tuple[int, int]]: 9x9 nodes for the default geometry.
        """
        return [
            (x, y)
            for y in range(0, self.size + 1, self.step)
            for x in range(0, self.size + 1, self.step)
        ]

    def neighbors(self, node):
        """Yield the intersections directly connected to ``node`` by a street.

        Args:
            node: (x, y) intersection.

        Yields:
            tuple[int, int]: adjacent intersections.
        """
        x, y = node
        for dx, dy in ((self.step, 0), (-self.step, 0), (0, self.step), (0, -self.step)):
            candidate = (x + dx, y + dy)
            if self.is_intersection(*candidate):
                yield candidate

    def find_path(self, start, goal, occupied=None):
        """Compute the cheapest street path from ``start`` to ``goal``.

        Args:
            start: (x, y) intersection where travel begins.
            goal: (x, y) intersection to reach.
            occupied: optional set of intersections occupied by other riders.

        Returns:
            list[tuple[int, int]]: nodes visited after ``start``, ending with
            ``goal``. Empty when ``start == goal``.

        Raises:
            ValueError: if either point is not an intersection or no path exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        for point in (start, goal):
            if not self.is_intersection(*point):
                raise ValueError("%s is not a street intersection" % (point,))
        if start == goal:
            return []

        occupied = occupied or set()
        best = {start: 0}
        previous = {}
        counter = itertools.count()
        heap = [(0, next(counter), start)]
        while heap:
            cost, _, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > best.get(node, math.inf):
                continue
            for neighbor in self.neighbors(node):
                step_cost = 1 + (settings.OCCUPIED_PENALTY if neighbor in occupied else 0)
                new_cost = cost + step_cost
                if new_cost < best.get(neighbor, math.inf):
                    best[neighbor] = new_cost
                    previous[neighbor] = node
                    heapq.heappush(heap, (new_cost, next(counter), neighbor))

        if goal not in previous:
            raise ValueError("no street path from %s to %s" % (start, goal))

        path = []
        node = goal
        while node != start:
            path.append(node)
            node = previous[node]
        path.reverse()
        return path

    def route_distance(self, start, nodes):
        """Return the total travelled distance along consecutive nodes.

        Args:
            start: (x, y) starting point.
            nodes: ordered list of (x, y) points.

        Returns:
            int: sum of Manhattan distances between consecutive points.
        """
        total = 0
        current = start
        for node in nodes:
            total += self.manhattan(current, node)
            current = node
        return total
