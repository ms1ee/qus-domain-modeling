"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Every position used for movement is the center of a cell, computed as
``center = (coord // 100) * 100 + 50``. The planner runs a Dijkstra search over
(cell, direction) states so that routes prefer straight streets and minimize
right-angle turns. Cells occupied by other riders receive an extra cost, which
reduces path conflicts.
"""

import heapq
import logging

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plan axis-aligned routes on the 8x8 street grid.

    All methods are class methods or static methods, so no instance state is
    kept between calls.
    """

    MAP_SIZE = 800
    CELL_SIZE = 100
    GRID_SIZE = 8
    NO_DIRECTION = 4
    # Directions: east, north, west, south (indices used as direction IDs).
    DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
    STEP_COST = 2
    TURN_COST = 1
    AVOID_COST = 3

    @classmethod
    def clamp_index(cls, index):
        """Clamp a grid index to the valid range ``0..GRID_SIZE-1``.

        Args:
            index: Integer grid index.

        Returns:
            The clamped index.
        """
        return max(0, min(cls.GRID_SIZE - 1, index))

    @classmethod
    def cell_of(cls, x, y):
        """Return the grid cell ``(col, row)`` that contains a coordinate.

        Args:
            x: X coordinate (0-800).
            y: Y coordinate (0-800).

        Returns:
            Tuple ``(cell_x, cell_y)`` with values in ``0..7``.
        """
        return (cls.clamp_index(int(x) // cls.CELL_SIZE),
                cls.clamp_index(int(y) // cls.CELL_SIZE))

    @classmethod
    def center_of(cls, cell):
        """Return the center point of a grid cell.

        Args:
            cell: Tuple ``(cell_x, cell_y)``.

        Returns:
            Tuple ``(center_x, center_y)`` using ``cell*100 + 50``.
        """
        return (cell[0] * cls.CELL_SIZE + cls.CELL_SIZE // 2,
                cell[1] * cls.CELL_SIZE + cls.CELL_SIZE // 2)

    @classmethod
    def to_grid_center(cls, x, y):
        """Convert an arbitrary map coordinate to its cell center.

        Args:
            x: X coordinate (0-800).
            y: Y coordinate (0-800).

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        return cls.center_of(cls.cell_of(x, y))

    @classmethod
    def is_valid_coordinate(cls, value):
        """Check whether a value is an integer within the map range.

        Args:
            value: Value to check.

        Returns:
            True if ``value`` is an int (not bool) in ``0..800``.
        """
        return isinstance(value, int) and not isinstance(value, bool) \
            and 0 <= value <= cls.MAP_SIZE

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: Point tuple ``(x, y)``.
            b: Point tuple ``(x, y)``.

        Returns:
            Integer Manhattan distance.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_straight(start, goal):
        """Return True when two points share an x or y coordinate.

        This is the special case where the goal is directly above, below,
        left, or right of the start, so the route is a single straight line.

        Args:
            start: Start point tuple.
            goal: Goal point tuple.

        Returns:
            True for an axis-aligned straight move.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @classmethod
    def path_length(cls, points, start=None):
        """Return the total Manhattan length of a point sequence.

        Args:
            points: Sequence of point tuples.
            start: Optional starting point prepended to the sequence.

        Returns:
            Total length in map units.
        """
        sequence = list(points)
        if start is not None:
            sequence = [tuple(start)] + sequence
        total = 0
        for a, b in zip(sequence, sequence[1:]):
            total += cls.manhattan(a, b)
        return total

    @classmethod
    def plan(cls, start, goal, avoid=None):
        """Compute a route from ``start`` to ``goal`` along the street grid.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination position ``(x, y)``, normally a cell center.
            avoid: Optional set of cell tuples occupied by other riders. These
                cells are allowed but cost extra, to avoid conflicts.

        Returns:
            List of waypoint tuples, excluding the start and ending with
            ``goal``. Consecutive waypoints are axis-aligned.
        """
        avoid = avoid or set()
        goal = (int(goal[0]), int(goal[1]))
        start_cell = cls.cell_of(*start)
        goal_cell = cls.cell_of(*goal)
        if start_cell == goal_cell:
            return [goal]

        start_state = (start_cell, cls.NO_DIRECTION)
        best = {start_state: 0}
        prev = {}
        heap = [(0, start_cell[0], start_cell[1], cls.NO_DIRECTION)]
        end_state = None

        while heap:
            cost, cx, cy, direction = heapq.heappop(heap)
            state = ((cx, cy), direction)
            if cost > best.get(state, float("inf")):
                continue
            if (cx, cy) == goal_cell:
                end_state = state
                break
            for new_dir, (dx, dy) in enumerate(cls.DIRECTIONS):
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < cls.GRID_SIZE and 0 <= ny < cls.GRID_SIZE):
                    continue
                step = cls.STEP_COST
                if direction != cls.NO_DIRECTION and new_dir != direction:
                    step += cls.TURN_COST
                if (nx, ny) in avoid and (nx, ny) != goal_cell:
                    step += cls.AVOID_COST
                new_state = ((nx, ny), new_dir)
                new_cost = cost + step
                if new_cost < best.get(new_state, float("inf")):
                    best[new_state] = new_cost
                    prev[new_state] = state
                    heapq.heappush(heap, (new_cost, nx, ny, new_dir))

        if end_state is None:
            logger.warning("No grid path found from %s to %s", start, goal)
            return [goal]

        cells = []
        state = end_state
        while state in prev:
            cells.append(state[0])
            state = prev[state]
        cells.reverse()
        return [cls.center_of(cell) for cell in cells[:-1]] + [goal]

    @classmethod
    def plan_route(cls, start, stops, avoid=None):
        """Plan a continuous route through several stops in order.

        Used for the multi-destination path, for example rider -> restaurant
        -> customer.

        Args:
            start: Starting position ``(x, y)``.
            stops: Ordered list of destination positions.
            avoid: Optional set of occupied cells passed to ``plan``.

        Returns:
            Concatenated waypoint list, excluding the start point.
        """
        points = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            segment = cls.plan(current, stop, avoid)
            points.extend(segment)
            current = segment[-1]
        return points
