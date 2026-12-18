"""Grid-based path planning.

Routes are sequences of cell-centre waypoints. Consecutive waypoints are
always axis aligned (they lie on the same street), so the route consists
of straight segments joined by right-angle turns. Riders directly above,
below or beside the target use a straight-line special case. Other routes
are computed with breadth-first search over the 8x8 cell graph, avoiding
cells occupied by idle riders when possible to reduce conflicts.
"""

import logging
from collections import deque

import grid

logger = logging.getLogger(__name__)


class PathPlanner:
    """Compute waypoint routes on the 8x8 grid."""

    NEIGHBOR_STEPS = ((1, 0), (0, 1), (-1, 0), (0, -1))

    @staticmethod
    def is_special_case(start, goal):
        """Return True when start and goal share a street line.

        A rider is in the special case when the target is directly above
        or below it (same column) or directly beside it (same row).

        Args:
            start: ``(x, y)`` start position.
            goal: ``(x, y)`` target position.

        Returns:
            bool: True for straight-line movement.
        """
        s_cell = grid.cell_of(*start)
        g_cell = grid.cell_of(*goal)
        return s_cell[0] == g_cell[0] or s_cell[1] == g_cell[1]

    def plan(self, start, goal, occupied=None):
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` current position (may be off-centre).
            goal: ``(x, y)`` target position.
            occupied: Optional iterable of ``(x, y)`` positions to avoid.

        Returns:
            list: Waypoints (cell centres) to visit in order. Empty when
            the rider is already at the goal cell.
        """
        start_x, start_y = start
        s_point = grid.snap_to_center(start_x, start_y)
        g_point = grid.snap_to_center(*goal)
        prefix = [s_point] if s_point != (start_x, start_y) else []
        if s_point == g_point:
            return prefix
        if self.is_special_case(s_point, g_point):
            body = self._straight(s_point, g_point)
        else:
            body = self._bfs(s_point, g_point, occupied)
            if body is None:
                logger.debug("Occupancy blocked route; retrying open grid")
                body = self._bfs(s_point, g_point, None)
        return prefix + (body or [])

    def plan_route(self, start, stops, occupied=None):
        """Plan a continuous multi-destination route.

        Args:
            start: ``(x, y)`` starting position.
            stops: Ordered list of ``(x, y)`` destinations.
            occupied: Optional positions to avoid.

        Returns:
            list: Concatenated waypoint list for all legs.
        """
        path = []
        current = start
        for stop in stops:
            path.extend(self.plan(current, stop, occupied))
            current = grid.snap_to_center(*stop)
        return path

    @staticmethod
    def path_length(start, path):
        """Return the total Manhattan length of a waypoint path.

        Args:
            start: ``(x, y)`` starting point.
            path: List of waypoints.

        Returns:
            int: Total distance in map units.
        """
        total = 0
        current = start
        for point in path:
            total += grid.manhattan(current, point)
            current = point
        return total

    @staticmethod
    def _straight(s_point, g_point):
        """Return the straight-line waypoints along a shared street."""
        path = []
        x_value, y_value = s_point
        step_x = (g_point[0] > x_value) - (g_point[0] < x_value)
        step_y = (g_point[1] > y_value) - (g_point[1] < y_value)
        while (x_value, y_value) != g_point:
            if x_value != g_point[0]:
                x_value += step_x * grid.CELL_SIZE
            else:
                y_value += step_y * grid.CELL_SIZE
            path.append((x_value, y_value))
        return path

    def _bfs(self, s_point, g_point, occupied):
        """Breadth-first search over cell centres.

        Args:
            s_point: Snapped start point.
            g_point: Snapped goal point.
            occupied: Optional positions to treat as blocked.

        Returns:
            list or None: Waypoints from start (exclusive) to goal
            (inclusive), or None when no path exists.
        """
        start_cell = grid.cell_of(*s_point)
        goal_cell = grid.cell_of(*g_point)
        blocked = set()
        if occupied:
            blocked = {grid.cell_of(*pos) for pos in occupied}
            blocked.discard(goal_cell)
            blocked.discard(start_cell)
        queue = deque([start_cell])
        parent = {start_cell: None}
        while queue:
            current = queue.popleft()
            if current == goal_cell:
                break
            for d_col, d_row in self.NEIGHBOR_STEPS:
                nxt = (current[0] + d_col, current[1] + d_row)
                if not (0 <= nxt[0] < grid.GRID_DIM
                        and 0 <= nxt[1] < grid.GRID_DIM):
                    continue
                if nxt in parent or nxt in blocked:
                    continue
                parent[nxt] = current
                queue.append(nxt)
        if goal_cell not in parent:
            return None
        cells = []
        current = goal_cell
        while current != start_cell:
            cells.append(current)
            current = parent[current]
        cells.reverse()
        return [grid.center_of_cell(col, row) for col, row in cells]
