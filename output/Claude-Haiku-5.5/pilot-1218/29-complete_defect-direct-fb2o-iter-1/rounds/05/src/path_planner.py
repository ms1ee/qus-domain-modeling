"""Grid-based path planning with street preference and special cases."""

import heapq
import logging

from grid import GRID_SIZE, index_center, node_index

logger = logging.getLogger(__name__)

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_NO_DIR = -1


class PathPlanner:
    """Plans axis-aligned routes over the 8x8 street grid.

    Movement is restricted to streets (grid lines between neighbouring cell
    centres), so every produced path consists of horizontal and vertical
    segments with right-angle turns.

    Special cases:
        * Target directly above/below or left/right of the start: a straight
          street segment is used when it is not blocked.
        * Other riders occupying nodes incur a soft penalty, which steers
          routes around congestion and avoids deadlock (routes always exist).
    """

    TURN_PENALTY = 0.5
    OCCUPIED_PENALTY = 3.0

    def plan(self, start, goal, occupied=None):
        """Plan a path from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` map coordinate of the origin.
            goal: ``(x, y)`` map coordinate of the destination.
            occupied: Optional iterable of ``(i, j)`` nodes occupied by others.

        Returns:
            List of ``(x, y)`` node centres after ``start`` ending at ``goal``.
            Empty list if ``start`` and ``goal`` are the same node.
        """
        occupied = set(occupied or ())
        s = node_index(*start)
        g = node_index(*goal)
        if s == g:
            return []
        nodes = None
        if s[0] == g[0] or s[1] == g[1]:
            straight = self._straight_line(s, g)
            if not any(node in occupied for node in straight):
                nodes = straight
        if nodes is None:
            nodes = self._dijkstra(s, g, occupied)
        if nodes is None:
            logger.warning("No path found from %s to %s", s, g)
            return [index_center(*g)]
        return [index_center(i, j) for i, j in nodes]

    def plan_route(self, start, stops, occupied=None):
        """Plan one continuous route through several ordered stops.

        Args:
            start: ``(x, y)`` origin.
            stops: Ordered list of ``(x, y)`` destinations.
            occupied: Optional set of occupied ``(i, j)`` nodes.

        Returns:
            List of ``(x, y, stop_index)`` waypoints. ``stop_index`` is the
            index into ``stops`` for the waypoint that ends each leg, otherwise
            ``None``.
        """
        route = []
        current = start
        for index, stop in enumerate(stops):
            legs = self.plan(current, stop, occupied)
            if not legs:
                legs = [index_center(*node_index(*stop))]
            last = len(legs) - 1
            for k, (x, y) in enumerate(legs):
                route.append((x, y, index if k == last else None))
            current = stop
        return route

    @staticmethod
    def _straight_line(s, g):
        """Return nodes strictly after ``s`` up to and including ``g``."""
        if s[0] == g[0]:
            step = 1 if g[1] > s[1] else -1
            return [(s[0], j) for j in range(s[1] + step, g[1] + step, step)]
        step = 1 if g[0] > s[0] else -1
        return [(i, s[1]) for i in range(s[0] + step, g[0] + step, step)]

    def _dijkstra(self, s, g, occupied):
        """Find the cheapest street path; state includes last direction."""
        start_state = (s[0], s[1], _NO_DIR)
        best = {start_state: 0.0}
        previous = {}
        heap = [(0.0, start_state)]
        end_state = None
        while heap:
            cost, state = heapq.heappop(heap)
            if cost > best.get(state, float("inf")):
                continue
            i, j, last_dir = state
            if (i, j) == g:
                end_state = state
                break
            for k, (di, dj) in enumerate(_DIRECTIONS):
                ni, nj = i + di, j + dj
                if not (0 <= ni < GRID_SIZE and 0 <= nj < GRID_SIZE):
                    continue
                step_cost = 1.0
                if last_dir != _NO_DIR and k != last_dir:
                    step_cost += self.TURN_PENALTY
                if (ni, nj) in occupied:
                    step_cost += self.OCCUPIED_PENALTY
                new_state = (ni, nj, k)
                new_cost = cost + step_cost
                if new_cost < best.get(new_state, float("inf")):
                    best[new_state] = new_cost
                    previous[new_state] = state
                    heapq.heappush(heap, (new_cost, new_state))
        if end_state is None:
            return None
        nodes = []
        state = end_state
        while state != start_state:
            nodes.append((state[0], state[1]))
            state = previous[state]
        nodes.reverse()
        return nodes
