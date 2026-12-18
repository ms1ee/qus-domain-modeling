"""Grid-based path planning for the 8x8 food delivery map.

The map is an 800x800 coordinate space split into an 8x8 grid of 100x100
cells. Riders travel between cell centres (``50 + 100 * index``) with
axis-aligned steps. Cells on odd-numbered rows or columns form the street
network; they are cheaper to traverse than building blocks, so routes
prefer streets. Cells occupied by other riders receive a penalty, which
spreads riders out and reduces path conflicts.
"""

import heapq

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE

STREET_COST = 1
BLOCK_COST = 2
OCCUPIED_PENALTY = 4

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def clamp_index(value):
    """Convert a raw coordinate into a grid index.

    Args:
        value: Coordinate in the range 0-800 (abnormal values are clamped).

    Returns:
        Grid index in the range 0-7.
    """
    return min(max(int(value) // CELL_SIZE, 0), GRID_SIZE - 1)


def cell_center(index):
    """Return the coordinate of the centre of a grid index.

    Args:
        index: Grid index 0-7.

    Returns:
        Centre coordinate ``index * 100 + 50``.
    """
    return index * CELL_SIZE + CELL_SIZE // 2


def to_cell_center(value):
    """Snap a raw coordinate to the centre of its grid cell.

    Args:
        value: Raw coordinate (0-800).

    Returns:
        Cell-centre coordinate, e.g. 230 -> 250.
    """
    return cell_center(clamp_index(value))


def cell_of(x, y):
    """Return the ``(col, row)`` grid cell containing a point.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        Tuple ``(col, row)`` with both values in 0-7.
    """
    return clamp_index(x), clamp_index(y)


def is_street(col, row):
    """Return True when a grid cell belongs to the street network.

    Args:
        col: Column index (x).
        row: Row index (y).

    Returns:
        True for cells on odd-numbered rows or columns.
    """
    return col % 2 == 1 or row % 2 == 1


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Point ``(x, y)``.
        b: Point ``(x, y)``.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Computes right-angle, street-preferring routes on the 8x8 grid."""

    def plan(self, start, goal, occupied=None):
        """Plan a route from ``start`` to ``goal``.

        Special case: when the goal is directly above/below or left/right of
        the start, a straight line is used if no occupied cell blocks it.

        Args:
            start: Current point ``(x, y)``.
            goal: Destination point ``(x, y)``.
            occupied: Optional iterable of ``(col, row)`` cells occupied by
                other riders; these cells are penalised.

        Returns:
            List of waypoints ``(x, y)`` (cell centres) excluding the start
            and ending at the goal. Empty if already at the goal.
        """
        start = tuple(start)
        goal = tuple(goal)
        occupied = set(occupied or ())
        if start == goal:
            return []
        start_cell = cell_of(*start)
        goal_cell = cell_of(*goal)
        if start_cell == goal_cell:
            return [goal]

        nodes = self._straight_line(start_cell, goal_cell, occupied)
        if nodes is None:
            nodes = self._dijkstra(start_cell, goal_cell, occupied)

        waypoints = [(cell_center(col), cell_center(row)) for col, row in nodes[1:]]
        waypoints[-1] = goal
        return waypoints

    def plan_route(self, start, stops, occupied=None):
        """Plan a continuous route visiting several stops in order.

        Args:
            start: Current point ``(x, y)``.
            stops: Ordered list of stop points, e.g. restaurant then customer.
            occupied: Optional occupied cells (see :meth:`plan`).

        Returns:
            Concatenated waypoint list covering every stop.
        """
        path = []
        current = tuple(start)
        for stop in stops:
            path.extend(self.plan(current, stop, occupied))
            current = tuple(stop)
        return path

    def _straight_line(self, start_cell, goal_cell, occupied):
        """Return a straight column/row path, or None if not applicable.

        Args:
            start_cell: ``(col, row)`` of the start.
            goal_cell: ``(col, row)`` of the goal.
            occupied: Set of occupied cells.

        Returns:
            List of cells including both ends, or None.
        """
        sc, sr = start_cell
        gc, gr = goal_cell
        if sc != gc and sr != gr:
            return None
        if sc == gc:
            step = 1 if gr > sr else -1
            nodes = [(sc, row) for row in range(sr, gr + step, step)]
        else:
            step = 1 if gc > sc else -1
            nodes = [(col, sr) for col in range(sc, gc + step, step)]
        if any(node in occupied for node in nodes[1:-1]):
            return None
        return nodes

    def _dijkstra(self, start_cell, goal_cell, occupied):
        """Find the cheapest cell sequence between two cells.

        Args:
            start_cell: ``(col, row)`` of the start.
            goal_cell: ``(col, row)`` of the goal.
            occupied: Set of occupied cells.

        Returns:
            List of cells from start to goal inclusive.
        """
        best = {start_cell: 0}
        previous = {}
        heap = [(0, start_cell)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal_cell:
                break
            if cost > best.get(node, float("inf")):
                continue
            col, row = node
            for d_col, d_row in _DIRECTIONS:
                n_col, n_row = col + d_col, row + d_row
                if not (0 <= n_col < GRID_SIZE and 0 <= n_row < GRID_SIZE):
                    continue
                nxt = (n_col, n_row)
                new_cost = cost + self._step_cost(nxt, goal_cell, occupied)
                if new_cost < best.get(nxt, float("inf")):
                    best[nxt] = new_cost
                    previous[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))

        path = [goal_cell]
        while path[-1] != start_cell:
            path.append(previous[path[-1]])
        path.reverse()
        return path

    @staticmethod
    def _step_cost(cell, goal_cell, occupied):
        """Return the cost of entering a grid cell.

        Args:
            cell: Cell being entered.
            goal_cell: Destination cell (never penalised for occupancy).
            occupied: Set of occupied cells.

        Returns:
            Integer movement cost.
        """
        cost = STREET_COST if is_street(*cell) else BLOCK_COST
        if cell != goal_cell and cell in occupied:
            cost += OCCUPIED_PENALTY
        return cost
