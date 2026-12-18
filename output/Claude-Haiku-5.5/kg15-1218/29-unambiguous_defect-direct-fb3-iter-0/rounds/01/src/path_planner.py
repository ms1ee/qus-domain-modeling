"""Grid-based path planning for the food delivery dispatch simulator.

The city is an 800x800 unit map divided into an 8x8 grid of 100x100 cells.
Streets run along the lines where ``x % 100 == 0`` or ``y % 100 == 0``.
Points where both coordinates are multiples of 100 are intersections
(restaurant/customer locations). Routes are planned between intersections,
so every movement step is axis-aligned and stays on a street. A point that
lies on a street between two intersections (mid-block) is a valid rider
position; routes from such a point first reach one of the two street
endpoints.
"""

import heapq
import logging

import config

logger = logging.getLogger(__name__)

NODE_STEP = config.NODE_STEP
MAP_MIN = config.MAP_MIN
MAP_MAX = config.MAP_MAX

NODES = tuple(
    (x, y)
    for x in range(MAP_MIN, MAP_MAX + 1, NODE_STEP)
    for y in range(MAP_MIN, MAP_MAX + 1, NODE_STEP)
)

# Direction index 0 means "no previous direction".
DIRECTIONS = ((0, 1), (0, -1), (1, 0), (-1, 0))
_INF = float("inf")


class PathPlanner:
    """Plans street-following routes on the intersection graph.

    The planner uses Dijkstra's algorithm over (node, direction) states so
    that turns can be penalised. Nodes already occupied by other riders
    receive a congestion penalty, which spreads traffic across streets and
    reduces path conflicts.
    """

    def __init__(self):
        """Create a planner using the configured penalty weights."""
        self.turn_penalty = float(config.get_setting("turn_penalty"))
        self.congestion_penalty = float(
            config.get_setting("congestion_penalty")
        )

    @staticmethod
    def is_in_bounds(x, y):
        """Return True if the point lies inside the 800x800 map."""
        return MAP_MIN <= x <= MAP_MAX and MAP_MIN <= y <= MAP_MAX

    @staticmethod
    def is_road(x, y):
        """Return True if the point lies on a street grid line."""
        return PathPlanner.is_in_bounds(x, y) and (
            x % NODE_STEP == 0 or y % NODE_STEP == 0
        )

    @staticmethod
    def is_intersection(x, y):
        """Return True if the point is a street intersection node."""
        return (
            PathPlanner.is_in_bounds(x, y)
            and x % NODE_STEP == 0
            and y % NODE_STEP == 0
        )

    @staticmethod
    def snap_to_intersection(x, y):
        """Snap arbitrary coordinates to the nearest intersection.

        Coordinates are rounded half-up to the nearest multiple of 100 and
        clamped to the map boundaries.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            tuple: ``(x, y)`` intersection coordinates.
        """

        def _snap(value):
            snapped = (int(value) + NODE_STEP // 2) // NODE_STEP * NODE_STEP
            return min(max(snapped, MAP_MIN), MAP_MAX)

        return _snap(x), _snap(y)

    @staticmethod
    def spawn_node(rider_id):
        """Return a deterministic starting road position for a rider.

        Riders start mid-block on a street, not at a restaurant/customer
        intersection. Odd IDs start on a horizontal street, even IDs on a
        vertical street.

        Args:
            rider_id: Positive integer rider identifier.

        Returns:
            tuple: ``(x, y)`` road position.
        """
        if rider_id % 2:
            col = (rider_id * 3) % config.GRID_DIM
            row = (rider_id * 5) % (config.GRID_DIM + 1)
            return (col * NODE_STEP + NODE_STEP // 2, row * NODE_STEP)
        col = (rider_id * 3) % config.GRID_DIM
        row = (rider_id * 5) % config.GRID_DIM
        return (col * NODE_STEP, row * NODE_STEP + NODE_STEP // 2)

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def route_length(nodes):
        """Return the total street length along a sequence of points."""
        return sum(
            PathPlanner.manhattan(a, b) for a, b in zip(nodes, nodes[1:])
        )

    @staticmethod
    def neighbours(node):
        """Yield the intersections directly connected to ``node``."""
        for dx, dy in DIRECTIONS:
            nxt = (node[0] + dx * NODE_STEP, node[1] + dy * NODE_STEP)
            if PathPlanner.is_in_bounds(*nxt):
                yield nxt

    def plan(self, start, goal, occupied=None):
        """Compute a street route between two intersections.

        Args:
            start: Starting intersection ``(x, y)``.
            goal: Destination intersection ``(x, y)``.
            occupied: Optional set of intersections used by other riders.

        Returns:
            list: Intersections after ``start`` up to and including ``goal``.
            An empty list means the start already equals the goal.

        Raises:
            ValueError: If either point is not an intersection.
            RuntimeError: If no route exists (should not happen on this grid).
        """
        start = tuple(start)
        goal = tuple(goal)
        if not (
            PathPlanner.is_intersection(*start)
            and PathPlanner.is_intersection(*goal)
        ):
            raise ValueError(f"Route endpoints must be intersections: "
                             f"{start} -> {goal}")
        if start == goal:
            return []

        occupied = set(occupied or ())
        best = {(start, 0): 0.0}
        prev = {}
        heap = [(0.0, start, 0)]
        end_key = None

        while heap:
            cost, node, last_dir = heapq.heappop(heap)
            key = (node, last_dir)
            if cost > best.get(key, _INF):
                continue
            if node == goal:
                end_key = key
                break
            for dir_index, (dx, dy) in enumerate(DIRECTIONS, start=1):
                nxt = (node[0] + dx * NODE_STEP, node[1] + dy * NODE_STEP)
                if not PathPlanner.is_in_bounds(*nxt):
                    continue
                step = 1.0
                if last_dir and last_dir != dir_index:
                    step += self.turn_penalty
                if nxt in occupied and nxt != goal:
                    step += self.congestion_penalty
                new_cost = cost + step
                next_key = (nxt, dir_index)
                if new_cost < best.get(next_key, _INF):
                    best[next_key] = new_cost
                    prev[next_key] = key
                    heapq.heappush(heap, (new_cost, nxt, dir_index))

        if end_key is None:
            raise RuntimeError(f"No route from {start} to {goal}")

        path = []
        key = end_key
        while key in prev:
            path.append(key[0])
            key = prev[key]
        path.reverse()
        if path and path[0] == start:
            path.pop(0)
        logger.debug("Planned route %s -> %s: %s", start, goal, path)
        return path

    def plan_from_point(self, start, goal, occupied=None):
        """Compute a route from any road position (including mid-block).

        If ``start`` is mid-block, the route begins with whichever of the two
        street endpoints gives the lower total travel distance.

        Args:
            start: Current road position ``(x, y)``.
            goal: Destination intersection ``(x, y)``.
            occupied: Optional set of intersections used by other riders.

        Returns:
            list: Ordered points to visit after ``start``.
        """
        x, y = int(start[0]), int(start[1])
        goal = PathPlanner.snap_to_intersection(*goal)
        if not PathPlanner.is_in_bounds(x, y):
            raise ValueError(f"Position outside map: {(x, y)}")
        if PathPlanner.is_intersection(x, y):
            return self.plan((x, y), goal, occupied)
        if y % NODE_STEP == 0:
            low = x // NODE_STEP * NODE_STEP
            candidates = [(low, y), (min(low + NODE_STEP, MAP_MAX), y)]
        elif x % NODE_STEP == 0:
            low = y // NODE_STEP * NODE_STEP
            candidates = [(x, low), (x, min(low + NODE_STEP, MAP_MAX))]
        else:
            return self.plan(
                PathPlanner.snap_to_intersection(x, y), goal, occupied
            )

        best = None
        for candidate in candidates:
            leg = self.plan(candidate, goal, occupied)
            route = [candidate] + leg
            cost = (PathPlanner.manhattan((x, y), candidate)
                    + PathPlanner.route_length(route))
            if best is None or cost < best[0]:
                best = (cost, route)
        return best[1]
