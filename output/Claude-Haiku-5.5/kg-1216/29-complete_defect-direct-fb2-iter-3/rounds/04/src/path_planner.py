"""Grid-based path planning for the 8x8 food delivery map.

The map is an 800x800 coordinate system split into 8x8 cells of 100x100
units. Each cell centre is a routing node at ``(i * 100 + 50, j * 100 + 50)``.
Streets connect horizontally and vertically adjacent nodes, so every move is
a straight step along a street. The planner minimises a cost that adds a
penalty for each right-angle turn, which prefers straight, street-aligned
routes.
"""

import heapq
import math

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
HALF_CELL = CELL_SIZE // 2
DIRECTIONS = ((0, -1), (0, 1), (-1, 0), (1, 0))
NO_DIRECTION = -1


def clamp(value, low, high):
    """Clamp ``value`` into the closed interval [low, high]."""
    return max(low, min(high, value))


def to_grid_index(value):
    """Convert a map coordinate in [0, 800] into a grid index in [0, 7].

    Values at or beyond the map edge are clamped to the outermost cell.
    """
    return clamp(int(value) // CELL_SIZE, 0, GRID_SIZE - 1)


def grid_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Implements ``center = (grid // 100) * 100 + 50`` with boundary clamping.
    """
    return to_grid_index(value) * CELL_SIZE + HALF_CELL


def to_node(point):
    """Return the grid node index ``(i, j)`` containing ``point``."""
    return (to_grid_index(point[0]), to_grid_index(point[1]))


def node_to_point(node):
    """Return the cell-centre coordinate ``(x, y)`` of grid node ``(i, j)``."""
    return (node[0] * CELL_SIZE + HALF_CELL, node[1] * CELL_SIZE + HALF_CELL)


def snap_point(point):
    """Return the centre coordinate of the cell containing ``point``."""
    return node_to_point(to_node(point))


def manhattan(a, b):
    """Return the Manhattan (street) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_aligned(a, b):
    """Return True when ``a`` and ``b`` share a column or row.

    This is the special case of a target directly above, below, left or
    right of the rider, which is served by a straight-line move.
    """
    return a[0] == b[0] or a[1] == b[1]


def route_length(start, points):
    """Return the total Manhattan length of a route starting at ``start``."""
    total = 0
    current = start
    for point in points:
        total += manhattan(current, point)
        current = point
    return total


class PathPlanner:
    """Grid-based pathfinder preferring streets and few right-angle turns.

    The search runs Dijkstra over states ``(i, j, direction)``. A step costs
    ``STEP_COST``, and changing direction adds ``TURN_COST``. A start point
    that is not on a cell centre first moves to the centre of its cell.
    """

    STEP_COST = 10
    TURN_COST = 5

    def plan(self, start, goal):
        """Compute a street route from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` starting coordinate.
            goal: ``(x, y)`` destination coordinate.

        Returns:
            A list of ``(x, y)`` points visited after ``start``, ending at the
            goal's cell centre. When ``start`` is off a cell centre, the
            first point is the centre of its cell. The list is empty when the
            start is already at the goal's cell centre.
        """
        start_node = to_node(start)
        goal_node = to_node(goal)
        start_center = node_to_point(start_node)
        prefix = [] if tuple(start) == start_center else [start_center]
        if start_node == goal_node:
            return prefix if start_center != goal and not prefix else (
                prefix if prefix and node_to_point(goal_node) == start_center else []
            )

        start_state = (start_node[0], start_node[1], NO_DIRECTION)
        best = {start_state: 0}
        previous = {}
        heap = [(0, start_state)]
        found = None

        while heap:
            cost, state = heapq.heappop(heap)
            if cost > best.get(state, math.inf):
                continue
            i, j, direction = state
            if (i, j) == goal_node:
                found = state
                break
            for k, (di, dj) in enumerate(DIRECTIONS):
                ni, nj = i + di, j + dj
                if not (0 <= ni < GRID_SIZE and 0 <= nj < GRID_SIZE):
                    continue
                turn = direction != NO_DIRECTION and direction != k
                step = self.STEP_COST + (self.TURN_COST if turn else 0)
                next_state = (ni, nj, k)
                next_cost = cost + step
                if next_cost < best.get(next_state, math.inf):
                    best[next_state] = next_cost
                    previous[next_state] = state
                    heapq.heappush(heap, (next_cost, next_state))

        if found is None:
            return prefix

        nodes = []
        state = found
        while state != start_state:
            nodes.append(node_to_point((state[0], state[1])))
            state = previous[state]
        nodes.reverse()
        return prefix + nodes

    def plan_multi(self, start, stops):
        """Plan a continuous route through several stops in order.

        Used for the restaurant-then-customer route. Each leg starts from the
        previous stop, so the result is one connected polyline.

        Args:
            start: ``(x, y)`` starting coordinate.
            stops: Ordered list of ``(x, y)`` destinations.

        Returns:
            Concatenated list of points after ``start``.
        """
        points = []
        current = start
        for stop in stops:
            leg = self.plan(current, stop)
            points.extend(leg)
            current = snap_point(stop)
        return points
