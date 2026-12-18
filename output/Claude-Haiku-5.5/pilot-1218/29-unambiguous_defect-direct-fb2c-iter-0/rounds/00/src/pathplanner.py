"""Grid-based path planning for the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Streets run along grid lines, i.e.
every point whose x or y coordinate is a multiple of 100 lies on a road.
Intersections (multiples of 100 in both axes) are the location points used
for restaurants, customers and rider stops.

Routes are computed with Dijkstra's algorithm over (node, direction) states.
A small turn penalty makes the planner prefer straight runs and right-angle
turns, and naturally produces straight approaches when a target lies directly
above or below the rider.
"""

import heapq
import math
import random

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE
TURN_PENALTY = 10
NODES = tuple(
    (x, y)
    for x in range(0, MAP_SIZE + 1, CELL_SIZE)
    for y in range(0, MAP_SIZE + 1, CELL_SIZE)
)
_DIRECTIONS = ((CELL_SIZE, 0), (-CELL_SIZE, 0), (0, CELL_SIZE), (0, -CELL_SIZE))


def snap(value):
    """Clamp a coordinate to the map and snap it to the nearest 100-unit line.

    Args:
        value: Raw coordinate (any integer).

    Returns:
        An integer in [0, 800] that is a multiple of 100.
    """
    value = max(0, min(MAP_SIZE, int(value)))
    return int(math.floor(value / CELL_SIZE + 0.5)) * CELL_SIZE


class PathPlanner:
    """Static helper collection implementing grid pathfinding rules."""

    @staticmethod
    def is_node(point):
        """Return True if ``point`` is an intersection (both axes multiple of 100)."""
        x, y = point
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0 and PathPlanner.in_bounds(point)

    @staticmethod
    def is_on_street(point):
        """Return True if ``point`` lies on a street (x or y on a grid line)."""
        x, y = point
        return (x % CELL_SIZE == 0 or y % CELL_SIZE == 0) and PathPlanner.in_bounds(point)

    @staticmethod
    def in_bounds(point):
        """Return True if ``point`` lies inside the 0-800 map area."""
        x, y = point
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def route_length(points):
        """Return the total street length of a polyline given as a point list."""
        return sum(
            PathPlanner.manhattan(a, b) for a, b in zip(points, points[1:])
        )

    @staticmethod
    def random_road_point():
        """Return a random intersection on the road network."""
        return random.choice(NODES)

    @staticmethod
    def route(start, goal):
        """Compute a street route between two intersections.

        Args:
            start: (x, y) intersection where the route begins.
            goal: (x, y) intersection where the route ends.

        Returns:
            List of intersections to visit in order, excluding ``start`` and
            including ``goal``. Empty list if start equals goal or no route exists.

        Raises:
            ValueError: If either endpoint is not an intersection.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if not (PathPlanner.is_node(start) and PathPlanner.is_node(goal)):
            raise ValueError(f"route endpoints must be intersections: {start} -> {goal}")

        begin = (start, -1)
        dist = {begin: 0}
        parent = {}
        heap = [(0, start, -1)]
        end = None
        while heap:
            cost, node, direction = heapq.heappop(heap)
            if cost > dist.get((node, direction), math.inf):
                continue
            if node == goal:
                end = (node, direction)
                break
            for idx, (dx, dy) in enumerate(_DIRECTIONS):
                nxt = (node[0] + dx, node[1] + dy)
                if not PathPlanner.in_bounds(nxt):
                    continue
                turn = direction != -1 and direction != idx
                new_cost = cost + CELL_SIZE + (TURN_PENALTY if turn else 0)
                state = (nxt, idx)
                if new_cost < dist.get(state, math.inf):
                    dist[state] = new_cost
                    parent[state] = (node, direction)
                    heapq.heappush(heap, (new_cost, nxt, idx))

        if end is None:
            return []
        path = []
        state = end
        while state != begin:
            path.append(state[0])
            state = parent[state]
        path.reverse()
        return path

    @staticmethod
    def is_blocked(node, rider, riders):
        """Check whether ``node`` is occupied by another idle rider.

        Idle riders standing on the next node of a route are treated as an
        obstacle. The caller limits how long a rider may wait, which prevents
        deadlocks between riders.

        Args:
            node: Next intersection on the route.
            rider: The rider asking whether it may proceed.
            riders: All riders currently in the system.

        Returns:
            True if another idle rider occupies ``node``.
        """
        for other in riders:
            if other is rider or other.orders:
                continue
            if (other.x, other.y) == tuple(node):
                return True
        return False
