"""Grid-based path planning for the 8x8 street map.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Each cell has a centre point (``gx * 100 + 50``, ``gy * 100 + 50``).
The centre lines of the cells form the streets, so every movement between
adjacent cell centres is a straight horizontal or vertical street segment.
Paths are found with Dijkstra's algorithm over (cell, direction) states, where
a right-angle turn costs more than going straight, so streets are preferred
and the number of turns is minimised.
"""

import heapq

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
STEP_COST = 10
TURN_COST = 5
DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_NO_DIRECTION = -1


class PathPlanner:
    """Static helper class providing grid-based route computation."""

    GRID_SIZE = GRID_SIZE

    @staticmethod
    def cell_of(x, y):
        """Return the grid cell indices ``(gx, gy)`` containing a coordinate.

        Coordinates outside the map are clamped to the nearest edge cell.

        Args:
            x: Horizontal coordinate (0-800).
            y: Vertical coordinate (0-800).

        Returns:
            A tuple ``(gx, gy)`` with each value in the range 0-7.
        """
        gx = min(max(int(x) // CELL_SIZE, 0), GRID_SIZE - 1)
        gy = min(max(int(y) // CELL_SIZE, 0), GRID_SIZE - 1)
        return gx, gy

    @staticmethod
    def node_of(gx, gy):
        """Return the centre point coordinates of a grid cell.

        Args:
            gx: Cell column index (0-7).
            gy: Cell row index (0-7).

        Returns:
            A tuple ``(x, y)`` with ``x = gx * 100 + 50`` and ``y = gy * 100 + 50``.
        """
        return gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE + CELL_SIZE // 2

    @staticmethod
    def plan(start, goal):
        """Compute a street-following path between two grid points.

        The returned list excludes the start point and ends at the centre
        node of the goal cell. If the start is not on a cell centre, the
        centre of its own cell is the first waypoint, so the rider always
        reaches the street network before it turns.

        Args:
            start: Tuple ``(x, y)`` of the starting point.
            goal: Tuple ``(x, y)`` of the destination point.

        Returns:
            List of ``(x, y)`` waypoints from start (exclusive) to goal (inclusive).
        """
        start_pos = (int(start[0]), int(start[1]))
        start_cell = PathPlanner.cell_of(start_pos[0], start_pos[1])
        goal_cell = PathPlanner.cell_of(goal[0], goal[1])
        goal_node = PathPlanner.node_of(*goal_cell)
        start_node = PathPlanner.node_of(*start_cell)
        lead = [] if start_pos == start_node else [start_node]

        if start_cell == goal_cell:
            return [] if start_pos == goal_node else [goal_node]

        origin = (start_cell[0], start_cell[1], _NO_DIRECTION)
        best = {origin: 0}
        parent = {}
        heap = [(0, origin)]
        found = None

        while heap:
            cost, state = heapq.heappop(heap)
            if cost > best.get(state, float("inf")):
                continue
            gx, gy, direction = state
            if (gx, gy) == goal_cell:
                found = state
                break
            for next_dir, (dx, dy) in enumerate(DIRECTIONS):
                nx, ny = gx + dx, gy + dy
                if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
                    continue
                step = STEP_COST
                if direction != _NO_DIRECTION and next_dir != direction:
                    step += TURN_COST
                next_state = (nx, ny, next_dir)
                new_cost = cost + step
                if new_cost < best.get(next_state, float("inf")):
                    best[next_state] = new_cost
                    parent[next_state] = state
                    heapq.heappush(heap, (new_cost, next_state))

        if found is None:
            return []

        chain = [found]
        while chain[-1] in parent:
            chain.append(parent[chain[-1]])
        chain.reverse()
        return lead + [PathPlanner.node_of(gx, gy) for gx, gy, _ in chain[1:]]

    @staticmethod
    def plan_route(start, stops):
        """Build one continuous route that visits several stops in order.

        Args:
            start: Tuple ``(x, y)`` of the starting point.
            stops: Ordered list of ``(x, y)`` destinations.

        Returns:
            List of ``(x, y)`` waypoints covering every leg of the route.
        """
        points = []
        current = start
        for stop in stops:
            points.extend(PathPlanner.plan(current, stop))
            current = stop
        return points

    @staticmethod
    def path_length(start, points):
        """Return the total Manhattan length of a route in units.

        Args:
            start: Tuple ``(x, y)`` where the route begins.
            points: Ordered list of ``(x, y)`` waypoints.

        Returns:
            Integer total length of the route.
        """
        total = 0
        current = start
        for point in points:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
