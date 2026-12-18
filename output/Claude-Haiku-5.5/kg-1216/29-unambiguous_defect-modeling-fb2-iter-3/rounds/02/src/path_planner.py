"""Grid-based path planning for riders.

Movement follows the street grid: a rider only ever travels along lines where
x or y is a multiple of 100. Routes are right-angle L-shapes (or straight
lines when the target is directly above/below/left/right of the rider).
A rider starting on a cell center (neither coordinate a multiple of 100) first
moves to the nearest street. A corner is only used when both legs lie on
streets. When the preferred corner is occupied by another idle rider, the
alternative corner is used to avoid path conflicts.
"""

import logging

import config

logger = logging.getLogger(__name__)


def manhattan(point_a, point_b):
    """Return the Manhattan distance between two points.

    Args:
        point_a (tuple[int, int]): First point.
        point_b (tuple[int, int]): Second point.

    Returns:
        int: |dx| + |dy|.
    """
    return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])


class GridCell:
    """One 100x100 cell of the 8x8 map.

    Attributes:
        grid_x (int): Column index (0-7).
        grid_y (int): Row index (0-7).
        cell_type (str): Descriptive type of the cell.
        is_road (bool): Whether the cell is bordered by streets.
    """

    __slots__ = ("grid_x", "grid_y", "cell_type", "is_road")

    def __init__(self, grid_x, grid_y, cell_type="block", is_road=True):
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.cell_type = cell_type
        self.is_road = is_road


class GridMap:
    """8x8 grid map representing the 800x800 coordinate system.

    Attributes:
        map_size (int): Side length of the map in units.
        cell_size (int): Side length of one cell in units.
        grid_dimension (int): Number of cells per side.
        cells (dict): Mapping ``(grid_x, grid_y) -> GridCell``.
    """

    def __init__(self):
        self.map_size = config.MAP_SIZE
        self.cell_size = config.CELL_SIZE
        self.grid_dimension = config.GRID_DIMENSION
        self.cells = {}
        for grid_x in range(self.grid_dimension):
            for grid_y in range(self.grid_dimension):
                self.cells[(grid_x, grid_y)] = GridCell(grid_x, grid_y)

    def cell_index(self, x, y):
        """Return the ``(grid_x, grid_y)`` index of the cell containing a point.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            tuple[int, int]: Cell index, clamped to the grid.
        """
        grid_x = min(max(x // self.cell_size, 0), self.grid_dimension - 1)
        grid_y = min(max(y // self.cell_size, 0), self.grid_dimension - 1)
        return grid_x, grid_y

    def cell_at(self, x, y):
        """Return the GridCell containing the given point."""
        return self.cells[self.cell_index(x, y)]

    def is_street_point(self, x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True if the point is a street intersection (restaurant/customer site)."""
        return x % self.cell_size == 0 and y % self.cell_size == 0


class PathPlanner:
    """Plans street-following routes on the grid.

    Attributes:
        strategy (str): Name of the planning strategy in use.
        grid (GridMap): The grid map used for validation.
    """

    def __init__(self, strategy="street-first"):
        self.strategy = strategy
        self.grid = GridMap()

    @staticmethod
    def is_straight(start, goal):
        """Return True if the goal is directly above/below/left/right of start.

        This is the "special case" where the rider moves in one straight line.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    def plan(self, start, goal, occupied=None):
        """Plan a route from ``start`` to ``goal``.

        Args:
            start (tuple[int, int]): Current position (any road point).
            goal (tuple[int, int]): Destination (must be on a street).
            occupied (set[tuple[int, int]] | None): Points occupied by other
                riders that should be avoided as corners when possible.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start`` ending at ``goal``.
            Empty if the rider is already at the goal.

        Raises:
            ValueError: If the goal is not on a street.
        """
        cell = self.grid.cell_size
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not self.grid.is_street_point(goal[0], goal[1]):
            raise ValueError(f"goal {goal} is not on a street")
        if start == goal:
            return []

        # Rider is inside a block (e.g. a cell center): first reach the
        # street on its left, then continue along the street network.
        if start[0] % cell != 0 and start[1] % cell != 0:
            entry = ((start[0] // cell) * cell, start[1])
            logger.debug("Rider at %s entering street at %s", start, entry)
            return [entry] + self.plan(entry, goal, occupied)

        if self.is_straight(start, goal):
            # Special case: target directly above/below (or beside) the rider.
            return [goal]

        occupied = occupied or set()
        candidates = []
        # Horizontal-first leg runs along y = start.y, valid only on a street.
        if start[1] % cell == 0:
            candidates.append((goal[0], start[1]))
        # Vertical-first leg runs along x = start.x, valid only on a street.
        if start[0] % cell == 0:
            candidates.append((start[0], goal[1]))

        free = [c for c in candidates if c not in occupied]
        if free:
            corner = free[0]
            if corner != candidates[0]:
                logger.debug("Route %s->%s rerouted to avoid conflict",
                             start, goal)
        else:
            corner = candidates[0]
            logger.debug("Route %s->%s has unavoidable conflict", start, goal)
        return [corner, goal]

    def plan_route(self, start, stops, occupied=None):
        """Plan a continuous route through several stops in sequence.

        Args:
            start (tuple[int, int]): Starting position.
            stops (list[tuple[int, int]]): Ordered destinations.
            occupied (set | None): Points to avoid as corners.

        Returns:
            list[tuple[int, int]]: Concatenated waypoints for all legs.
        """
        points = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            points.extend(self.plan(current, stop, occupied))
            current = (int(stop[0]), int(stop[1]))
        return points

    def optimize_stop_order(self, start, stops):
        """Order stops greedily by nearest-neighbour distance.

        Args:
            start (tuple[int, int]): Starting position.
            stops (list[tuple[int, int]]): Unordered destinations.

        Returns:
            list[tuple[int, int]]: Reordered stops.
        """
        remaining = list(stops)
        ordered = []
        current = start
        while remaining:
            nearest = min(remaining, key=lambda p: manhattan(current, p))
            ordered.append(nearest)
            remaining.remove(nearest)
            current = nearest
        return ordered

    @staticmethod
    def path_length(start, points):
        """Return the total Manhattan length of a waypoint sequence."""
        total = 0
        current = start
        for point in points:
            total += manhattan(current, point)
            current = point
        return total
