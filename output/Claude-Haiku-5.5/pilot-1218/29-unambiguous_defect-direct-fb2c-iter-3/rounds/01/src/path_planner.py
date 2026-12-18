"""Grid-based path planning on the street network.

The map is an 800x800 area divided into 8x8 cells of 100x100 units. Points
whose coordinates are both multiples of 100 are location nodes (restaurants
and customers are placed on these). Every other point on a street, i.e. a
point where exactly one coordinate is a multiple of 100, is a road point.
Streets are the axis aligned lines connecting neighbouring nodes, so every
movement is either horizontal or vertical.
"""

import heapq
import itertools
import logging
import math

import config

logger = logging.getLogger("dispatch")

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def is_within_map(x, y):
    """Return True if the point lies inside the map bounds (inclusive)."""
    return config.COORD_MIN <= x <= config.MAP_SIZE and \
        config.COORD_MIN <= y <= config.MAP_SIZE


def is_intersection(x, y):
    """Return True if the point is a location node (both coordinates are
    multiples of the cell size and inside the map)."""
    step = config.CELL_SIZE
    return is_within_map(x, y) and x % step == 0 and y % step == 0


def is_on_road(x, y):
    """Return True if the point lies on a street (either coordinate is a
    multiple of the cell size) and inside the map."""
    step = config.CELL_SIZE
    return is_within_map(x, y) and (x % step == 0 or y % step == 0)


def all_intersections():
    """Return every location node of the map as a list of (x, y) tuples."""
    step = config.CELL_SIZE
    count = config.GRID_CELLS + 1
    return [(i * step, j * step) for i in range(count) for j in range(count)]


def road_points():
    """Return every road point that is not a location node.

    Points are sampled every half cell (50 units), so the list contains the
    mid-block positions along every street.

    Returns:
        list[tuple]: ``(x, y)`` road points, excluding location nodes.
    """
    half = config.CELL_SIZE // 2
    points = []
    for x in range(0, config.MAP_SIZE + 1, half):
        for y in range(0, config.MAP_SIZE + 1, half):
            if is_on_road(x, y) and not is_intersection(x, y):
                points.append((x, y))
    return points


def to_grid_point(x, y):
    """Snap raw coordinates to the nearest location node.

    Values are clamped to the map range first, then rounded half-up to the
    nearest multiple of the cell size, so the result is always a valid node.

    Args:
        x: Raw x coordinate (int or numeric string).
        y: Raw y coordinate (int or numeric string).

    Returns:
        tuple: ``(grid_x, grid_y)`` with both values multiples of 100.
    """
    step = config.CELL_SIZE

    def _snap(value):
        value = float(value)
        value = min(max(value, config.COORD_MIN), config.COORD_MAX)
        snapped = int(math.floor(value / step + 0.5)) * step
        return min(max(snapped, 0), config.MAP_SIZE)

    return _snap(x), _snap(y)


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def route_distance(nodes):
    """Return the total travelled length along a list of consecutive points.

    Args:
        nodes: Sequence of (x, y) points, each adjacent to the previous one.

    Returns:
        int: Sum of Manhattan distances between consecutive points.
    """
    return sum(manhattan(a, b) for a, b in zip(nodes, nodes[1:]))


class PathPlanner:
    """Dijkstra-based planner over the street network.

    The search state is ``(node, last_direction)`` so that right-angle turns
    can be penalised, which favours straight streets. Intersections occupied
    by other riders receive an extra cost so that routes spread out and
    congestion is reduced.
    """

    def plan(self, start, goal, occupied=None):
        """Compute a route from ``start`` to ``goal`` along streets.

        Args:
            start: Starting location node (x, y); both coordinates must be
                multiples of the cell size.
            goal: Destination location node (x, y).
            occupied: Optional iterable of nodes currently occupied by other
                riders; they are avoided where possible.

        Returns:
            list: Ordered list of nodes to visit, excluding ``start`` and
            ending with ``goal``. Empty if ``start == goal``.

        Raises:
            ValueError: If either point is not a location node.
            RuntimeError: If no route exists (should not happen on the grid).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not is_intersection(*start) or not is_intersection(*goal):
            raise ValueError(
                f"Route endpoints must be location nodes: {start} -> {goal}")
        if start == goal:
            return []

        blocked = set(occupied or ())
        step = config.CELL_SIZE
        counter = itertools.count()
        start_state = (start, None)
        best = {start_state: 0.0}
        parent = {}
        heap = [(0.0, next(counter), start_state)]
        end_state = None

        while heap:
            cost, _, state = heapq.heappop(heap)
            if cost > best.get(state, math.inf):
                continue
            node, last_dir = state
            if node == goal:
                end_state = state
                break
            for direction in DIRECTIONS:
                nxt = (node[0] + direction[0] * step,
                       node[1] + direction[1] * step)
                if not is_within_map(*nxt):
                    continue
                extra = 1.0
                if last_dir is not None and direction != last_dir:
                    extra += config.TURN_PENALTY
                if nxt in blocked and nxt != goal:
                    extra += config.OCCUPIED_PENALTY
                new_state = (nxt, direction)
                new_cost = cost + extra
                if new_cost < best.get(new_state, math.inf):
                    best[new_state] = new_cost
                    parent[new_state] = state
                    heapq.heappush(heap, (new_cost, next(counter), new_state))

        if end_state is None:
            raise RuntimeError(f"No route from {start} to {goal}")

        path = []
        state = end_state
        while state != start_state:
            path.append(state[0])
            state = parent[state]
        path.reverse()
        return path
