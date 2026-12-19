"""Grid-based path planning for riders on the 8x8 street map.

The map is an 800x800 coordinate system divided into 100x100 cells.
Streets run along the grid lines (x or y is a multiple of 100).  Routes are
built from axis-aligned legs, preferring corners whose legs run along streets
and avoiding corners already occupied by other riders.
"""

import logging

from config import CELL_SIZE, GRID_DIMENSION, MAP_SIZE

logger = logging.getLogger(__name__)


class GridMap:
    """Describes the 8x8 grid used by the simulator.

    Attributes:
        map_size (int): Width/height of the coordinate system (800).
        cell_size (int): Size of one grid cell (100).
        grid_dimension (int): Number of cells per row/column (8).
    """

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a grid description.

        Args:
            map_size (int): Coordinate system size.
            cell_size (int): Grid cell size.

        Raises:
            ValueError: If ``map_size`` is not a multiple of ``cell_size``.
        """
        if map_size % cell_size != 0:
            raise ValueError("map_size must be a multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def is_inside(self, x, y):
        """Return True when the point lies inside the map bounds."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def grid_index(self, coord):
        """Convert a coordinate into a grid cell index (clamped to the map).

        Args:
            coord (int): Coordinate value in units.

        Returns:
            int: Cell index in ``range(grid_dimension)``.
        """
        index = int(coord) // self.cell_size
        return min(max(index, 0), self.grid_dimension - 1)

    def cell_center(self, x, y):
        """Return the centre point of the grid cell containing (x, y).

        Uses ``center = (grid // 100) * 100 + 50`` for each axis.

        Args:
            x (int): Horizontal coordinate.
            y (int): Vertical coordinate.

        Returns:
            tuple[int, int]: Centre point of the cell.
        """
        half = self.cell_size // 2
        return (self.grid_index(x) * self.cell_size + half,
                self.grid_index(y) * self.cell_size + half)

    def is_street(self, x, y):
        """Return True when the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0


class PathPlanner:
    """Computes axis-aligned routes on the street grid.

    Attributes:
        grid (GridMap): Map description used for street detection.
    """

    def __init__(self, grid=None):
        """Create a planner.

        Args:
            grid (GridMap | None): Map description; defaults to the PRD map.
        """
        self.grid = grid or GridMap()

    @staticmethod
    def is_straight(start, goal):
        """Return True when goal is directly above/below or beside start.

        This is the "special location" case: the rider moves along a single
        straight line without any turn.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start, goal, occupied=None):
        """Plan waypoints from ``start`` to ``goal``.

        Args:
            start (tuple[int, int]): Current position.
            goal (tuple[int, int]): Destination position.
            occupied (set[tuple[int, int]] | None): Positions held by other
                riders; corners on these points are avoided when possible.

        Returns:
            list[tuple[int, int]]: Waypoints ending at ``goal`` (empty when
            ``start == goal``).  Every leg is axis-aligned.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if self.is_straight(start, goal):
            return [goal]

        occupied = occupied or set()
        sx, sy = start
        gx, gy = goal
        cs = self.grid.cell_size

        horizontal_first = (gx, sy)
        vertical_first = (sx, gy)
        candidates = [
            (horizontal_first, int(sy % cs == 0) + int(gx % cs == 0)),
            (vertical_first, int(sx % cs == 0) + int(gy % cs == 0)),
        ]

        def rank(item):
            corner, street_hits = item
            return (corner in occupied, -street_hits)

        corner = min(candidates, key=rank)[0]
        logger.debug("Planned route %s -> %s via %s", start, goal, corner)
        return [corner, goal]

    @staticmethod
    def path_length(start, waypoints):
        """Return the total Manhattan length of a waypoint sequence."""
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
