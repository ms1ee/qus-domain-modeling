"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate space divided into an 8x8 grid of 100x100
cells. Every cell has a center point ``(grid // 100) * 100 + 50``. Riders
travel between cell centers along streets (grid lines), so every movement is
horizontal or vertical and turns happen at cell centers (right-angle turns).

The planner uses Dijkstra's algorithm over (cell, heading) states. Turns cost
extra so that paths prefer straight streets, and cells occupied by other riders
cost extra so that riders spread out instead of queuing on one street, which
reduces path conflicts and deadlocks.
"""

import heapq
import itertools
import logging

from config import CELL_SIZE, GRID_DIM, MAP_SIZE

logger = logging.getLogger(__name__)

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
HALF_CELL = CELL_SIZE // 2


def clamp_coordinate(value):
    """Clamp a coordinate to the valid map range ``0..MAP_SIZE``."""
    return max(0, min(MAP_SIZE, int(value)))


def cell_index(coordinate):
    """Return the grid index (0..GRID_DIM-1) containing a 1-D coordinate.

    Out-of-range values, such as 800 which lies on the far border, are clamped
    to the nearest valid cell.
    """
    index = int(coordinate) // CELL_SIZE
    return max(0, min(GRID_DIM - 1, index))


def cell_center(coordinate):
    """Return the 1-D cell center for a coordinate: ``index * 100 + 50``."""
    return cell_index(coordinate) * CELL_SIZE + HALF_CELL


def point_center(x, y):
    """Convert a raw ``(x, y)`` point into its grid cell center point."""
    return cell_center(x), cell_center(y)


def cell_of(x, y):
    """Return the ``(column, row)`` grid cell index containing ``(x, y)``."""
    return cell_index(x), cell_index(y)


def cell_to_center(cell):
    """Return the center point of a ``(column, row)`` grid cell."""
    return cell[0] * CELL_SIZE + HALF_CELL, cell[1] * CELL_SIZE + HALF_CELL


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans right-angle routes across the 8x8 street grid."""

    def __init__(self, turn_penalty=0.5, occupied_penalty=2.0):
        """Create a planner.

        Args:
            turn_penalty: Extra cost added when changing direction.
            occupied_penalty: Extra cost for entering a cell occupied by
                another rider.

        Raises:
            ValueError: If either penalty is negative.
        """
        if turn_penalty < 0 or occupied_penalty < 0:
            raise ValueError("penalties must be non-negative")
        self.turn_penalty = float(turn_penalty)
        self.occupied_penalty = float(occupied_penalty)

    def plan_segment(self, start, goal, occupied=frozenset()):
        """Plan a route between two points.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination point.
            occupied: Iterable of ``(column, row)`` cells to avoid when possible.

        Returns:
            List of waypoint centers beginning with the start cell center and
            ending with the goal cell center. Consecutive waypoints differ on
            exactly one axis.
        """
        start_cell = cell_of(*start)
        goal_cell = cell_of(*goal)
        start_point = point_center(*start)
        if start_cell == goal_cell:
            return [start_point]

        occupied = set(occupied)
        counter = itertools.count()
        best = {(start_cell, None): 0.0}
        parent = {}
        heap = [(0.0, next(counter), start_cell, None)]
        goal_state = None

        while heap:
            cost, _, cell, heading = heapq.heappop(heap)
            if cost > best.get((cell, heading), float("inf")):
                continue
            if cell == goal_cell:
                goal_state = (cell, heading)
                break
            for direction in DIRECTIONS:
                nxt = (cell[0] + direction[0], cell[1] + direction[1])
                if not (0 <= nxt[0] < GRID_DIM and 0 <= nxt[1] < GRID_DIM):
                    continue
                step = 1.0
                if heading is not None and direction != heading:
                    step += self.turn_penalty
                if nxt in occupied:
                    step += self.occupied_penalty
                new_cost = cost + step
                state = (nxt, direction)
                if new_cost < best.get(state, float("inf")):
                    best[state] = new_cost
                    parent[state] = (cell, heading)
                    heapq.heappush(heap, (new_cost, next(counter), nxt, direction))

        if goal_state is None:  # pragma: no cover - grid is always connected
            logger.error("No path found from %s to %s", start_cell, goal_cell)
            return [start_point, cell_to_center(goal_cell)]

        path = []
        state = goal_state
        while state is not None:
            path.append(state[0])
            state = parent.get(state)
        path.reverse()

        waypoints = [start_point]
        for cell in path[1:]:
            waypoints.append(cell_to_center(cell))
        return waypoints

    def plan_route(self, start, destinations, occupied=frozenset()):
        """Plan a continuous route through several destinations in order.

        Args:
            start: ``(x, y)`` starting point.
            destinations: Sequence of ``(x, y)`` points visited in order, for
                example ``[restaurant, customer]``.
            occupied: Cells to avoid when possible.

        Returns:
            Concatenated list of waypoint centers starting at ``start``.
        """
        route = [point_center(*start)]
        current = route[0]
        for destination in destinations:
            segment = self.plan_segment(current, destination, occupied)
            route.extend(segment[1:])
            current = route[-1]
        return route

    @staticmethod
    def route_length(route):
        """Return the total Manhattan length of a route in map units."""
        return sum(manhattan(route[i], route[i + 1]) for i in range(len(route) - 1))

    @staticmethod
    def is_straight(route):
        """Return True when all waypoints lie on one row or one column."""
        if not route:
            return True
        return len({p[0] for p in route}) == 1 or len({p[1] for p in route}) == 1
