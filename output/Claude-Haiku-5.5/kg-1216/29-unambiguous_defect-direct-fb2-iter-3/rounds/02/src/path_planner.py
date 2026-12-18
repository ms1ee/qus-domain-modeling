"""Grid-based path planning for the food delivery dispatch simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Streets run along the grid lines, i.e. every point whose x or y
coordinate is a multiple of 100 lies on a road. Road intersections (points
where both coordinates are multiples of 100) form the routing graph.
Restaurants and customers are always located on these intersections.
"""

import heapq
import itertools
import logging

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 cells
TURN_PENALTY = 30          # extra cost for a right-angle turn (prefer straight streets)
CONFLICT_PENALTY = 60      # extra cost for passing a point occupied by another rider
DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_INF = float("inf")


def snap_coordinate(value):
    """Clamp a coordinate to the map and snap it to the nearest street line.

    Args:
        value: Integer-convertible coordinate, nominally in 0-800.

    Returns:
        An integer multiple of ``CELL_SIZE`` within ``[0, MAP_SIZE]``.
    """
    value = min(max(int(value), 0), MAP_SIZE)
    snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return min(max(snapped, 0), MAP_SIZE)


def cell_index(value):
    """Return the grid cell index (0-7) containing a coordinate value."""
    value = min(max(int(value), 0), MAP_SIZE)
    return min(value // CELL_SIZE, GRID_CELLS - 1)


def cell_center(value):
    """Return the cell centre coordinate: ``(grid_x // 100) * 100 + 50``."""
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


class PathPlanner:
    """Plans routes along the street grid.

    Routes are computed with Dijkstra's algorithm over states of the form
    ``(node, direction)``. Moving straight costs one block; each right-angle
    turn adds ``TURN_PENALTY`` so that paths prefer continuous streets. Points
    listed in ``avoid`` (occupied by other riders) add ``CONFLICT_PENALTY`` so
    that riders are routed around each other when a reasonable alternative
    exists. Because the grid is a connected graph, a route always exists, so
    planners never deadlock.
    """

    @staticmethod
    def in_bounds(x, y):
        """Return True if the point lies inside the 800x800 map."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def is_node(x, y):
        """Return True if the point is a road intersection (routing node)."""
        return (
            0 <= x <= MAP_SIZE
            and 0 <= y <= MAP_SIZE
            and x % CELL_SIZE == 0
            and y % CELL_SIZE == 0
        )

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def all_nodes():
        """Return every road intersection on the map (9 x 9 = 81 nodes)."""
        steps = range(0, MAP_SIZE + 1, CELL_SIZE)
        return [(x, y) for x in steps for y in steps]

    @classmethod
    def plan(cls, start, goal, avoid=None):
        """Compute a route from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` road intersection where the route begins.
            goal: ``(x, y)`` road intersection where the route ends.
            avoid: Optional collection of points to penalise (conflicts).

        Returns:
            List of intersections visited after ``start``, ending with
            ``goal``. Empty list if ``start`` equals ``goal``.

        Raises:
            ValueError: If start or goal is not a road intersection.
        """
        start = tuple(start)
        goal = tuple(goal)
        for point in (start, goal):
            if not cls.is_node(point[0], point[1]):
                raise ValueError(f"{point} is not a road intersection")
        if start == goal:
            return []

        avoid = frozenset(avoid) if avoid else frozenset()
        counter = itertools.count()
        start_state = (start, None)
        best = {start_state: 0}
        parent = {}
        heap = [(0, next(counter), start_state)]

        while heap:
            cost, _, state = heapq.heappop(heap)
            node, direction = state
            if node == goal:
                return cls._reconstruct(state, parent)
            if cost > best.get(state, _INF):
                continue
            for dx, dy in DIRECTIONS:
                nx = node[0] + dx * CELL_SIZE
                ny = node[1] + dy * CELL_SIZE
                if not cls.in_bounds(nx, ny):
                    continue
                step = CELL_SIZE
                if direction is not None and direction != (dx, dy):
                    step += TURN_PENALTY
                nxt = (nx, ny)
                if nxt in avoid and nxt != goal:
                    step += CONFLICT_PENALTY
                new_state = (nxt, (dx, dy))
                new_cost = cost + step
                if new_cost < best.get(new_state, _INF):
                    best[new_state] = new_cost
                    parent[new_state] = state
                    heapq.heappush(heap, (new_cost, next(counter), new_state))

        logger.error("No route found from %s to %s", start, goal)
        raise RuntimeError(f"no route from {start} to {goal}")

    @staticmethod
    def _reconstruct(state, parent):
        """Rebuild the node sequence leading to ``state`` (start excluded)."""
        path = []
        while state in parent:
            path.append(state[0])
            state = parent[state]
        path.reverse()
        return path
