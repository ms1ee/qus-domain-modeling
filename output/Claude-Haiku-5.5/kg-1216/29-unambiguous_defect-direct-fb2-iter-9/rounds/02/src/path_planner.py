"""Grid-based path planning for riders.

The map is an 800x800 area divided into 8x8 cells of 100x100 units. Streets
run along the lines x % 100 == 0 or y % 100 == 0; intersections are the
points where both coordinates are multiples of 100 (0..800). Restaurants and
customers are located on these intersections. Riders may stand anywhere on
a street, including mid-block points; every route is a sequence of
intersections connected by straight street segments.
"""

import heapq
import itertools
import logging

import config

logger = logging.getLogger(__name__)

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
NO_DIRECTION = -1


class PathPlanner:
    """Plans street-following routes on the 8x8 grid.

    Special cases:
        * Target directly above/below/left/right of the start: a straight
          street path is returned without searching.
        * Turns are penalised so routes prefer long straight streets.
        * Congested intersections (other riders) are penalised so riders
          spread out, which reduces path conflicts and jams. Riders never
          block each other, so deadlock cannot occur.
        * Riders standing mid-block first move to the nearest useful
          intersection along their street.
    """

    NODES_PER_SIDE = config.NODES_PER_SIDE

    @staticmethod
    def in_bounds(x, y):
        """Return True if (x, y) lies inside the 0..800 map.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return 0 <= x <= config.MAP_SIZE and 0 <= y <= config.MAP_SIZE

    @staticmethod
    def is_intersection(x, y):
        """Return True if (x, y) is a grid intersection (node).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return (PathPlanner.in_bounds(x, y)
                and x % config.CELL_SIZE == 0
                and y % config.CELL_SIZE == 0)

    @staticmethod
    def is_on_road(x, y):
        """Return True if (x, y) lies on a street.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return (PathPlanner.in_bounds(x, y)
                and (x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0))

    @staticmethod
    def snap_to_node(x, y):
        """Snap any coordinate pair to the nearest grid intersection.

        Args:
            x: X coordinate (any integer, clamped to 0..800).
            y: Y coordinate (any integer, clamped to 0..800).

        Returns:
            tuple: (x, y) of the nearest intersection.
        """
        return _snap_value(x), _snap_value(y)

    def plan(self, start, goal, congestion=None):
        """Compute a street route between two intersections.

        Args:
            start: (x, y) start point; snapped to the nearest intersection.
            goal: (x, y) destination; snapped to the nearest intersection.
            congestion: Optional dict mapping intersection -> number of
                other riders currently standing there.

        Returns:
            list[tuple]: Intersections visited after ``start``, ending with
            the goal. Empty if the start already equals the goal.
        """
        start = self.snap_to_node(start[0], start[1])
        goal = self.snap_to_node(goal[0], goal[1])
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            return self._straight_path(start, goal)
        return self._dijkstra(start, goal, congestion or {})

    def plan_from(self, position, goal, congestion=None):
        """Compute a route from an arbitrary road position to ``goal``.

        If the position is mid-block, the first element of the returned
        route is the adjacent intersection along the same street that gives
        the shortest overall trip; the rest of the route follows from there.

        Args:
            position: (x, y) current position on a street.
            goal: (x, y) destination intersection.
            congestion: Optional congestion map (see :meth:`plan`).

        Returns:
            list[tuple]: Route points, possibly empty if already at goal.
        """
        x, y = position
        if self.is_intersection(x, y):
            return self.plan((x, y), goal, congestion)
        if not self.is_on_road(x, y):
            return self.plan(self.snap_to_node(x, y), goal, congestion)

        candidates = []
        if x % config.CELL_SIZE == 0:
            low = y - y % config.CELL_SIZE
            candidates = [(x, low), (x, low + config.CELL_SIZE)]
        else:
            low = x - x % config.CELL_SIZE
            candidates = [(low, y), (low + config.CELL_SIZE, y)]
        candidates = [c for c in candidates if self.in_bounds(c[0], c[1])]
        goal_node = self.snap_to_node(goal[0], goal[1])

        def cost(candidate):
            return (abs(candidate[0] - x) + abs(candidate[1] - y)
                    + abs(candidate[0] - goal_node[0])
                    + abs(candidate[1] - goal_node[1]))

        best = min(candidates, key=cost)
        return [best] + self.plan(best, goal_node, congestion)

    def _straight_path(self, start, goal):
        """Return the straight street path between aligned points."""
        path = []
        x, y = start
        step_x = (goal[0] > x) - (goal[0] < x)
        step_y = (goal[1] > y) - (goal[1] < y)
        while (x, y) != goal:
            x += step_x * config.CELL_SIZE
            y += step_y * config.CELL_SIZE
            path.append((x, y))
        return path

    def _dijkstra(self, start, goal, congestion):
        """Search over (intersection, heading) states with turn penalties."""
        turn_penalty = float(config.get("turn_penalty"))
        congestion_penalty = float(config.get("congestion_penalty"))
        counter = itertools.count()
        start_state = (start, NO_DIRECTION)
        best = {start_state: 0.0}
        parent = {}
        heap = [(0.0, next(counter), start_state)]
        while heap:
            cost, _, state = heapq.heappop(heap)
            node, heading = state
            if cost > best.get(state, float("inf")):
                continue
            if node == goal:
                return self._rebuild(state, parent)
            for new_heading, (dx, dy) in enumerate(DIRECTIONS):
                nxt = (node[0] + dx * config.CELL_SIZE,
                       node[1] + dy * config.CELL_SIZE)
                if not self.in_bounds(nxt[0], nxt[1]):
                    continue
                step = 1.0
                if heading != NO_DIRECTION and new_heading != heading:
                    step += turn_penalty
                step += congestion.get(nxt, 0) * congestion_penalty
                new_state = (nxt, new_heading)
                new_cost = cost + step
                if new_cost < best.get(new_state, float("inf")):
                    best[new_state] = new_cost
                    parent[new_state] = state
                    heapq.heappush(heap, (new_cost, next(counter), new_state))
        logger.error("No route found from %s to %s", start, goal)
        return []

    @staticmethod
    def _rebuild(state, parent):
        """Rebuild the node sequence from the parent map."""
        path = []
        while state in parent:
            path.append(state[0])
            state = parent[state]
        path.reverse()
        return path


def _snap_value(value):
    """Clamp a coordinate to 0..800 and round to the nearest multiple of 100."""
    value = min(max(int(value), 0), config.MAP_SIZE)
    snapped = ((value + config.CELL_SIZE // 2) // config.CELL_SIZE) * config.CELL_SIZE
    return min(snapped, config.MAP_SIZE)
