"""Grid map and path planning for the food delivery simulator.

The city is an 800x800 unit square divided into an 8x8 grid of 100x100 cells.
Streets are the grid lines (every point whose x or y is a multiple of 100).
Restaurant and customer locations sit on street intersections (both x and y
are multiples of 100). Riders always move along streets, using right-angle
turns only at intersections.
"""

import logging

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
COORD_MIN = 0
COORD_MAX = MAP_SIZE


def _in_bounds(x, y):
    """Return True when both coordinates lie inside the map."""
    return COORD_MIN <= x <= COORD_MAX and COORD_MIN <= y <= COORD_MAX


class Cell:
    """A single 100x100 unit cell of the grid map."""

    def __init__(self, grid_x, grid_y):
        """Create a cell at grid index ``(grid_x, grid_y)``.

        Args:
            grid_x: Column index of the cell (0-based).
            grid_y: Row index of the cell (0-based).
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        # center_x = (grid_x // 100) * 100 + 50, expressed in cell indices.
        self.center_x = grid_x * CELL_SIZE + CELL_SIZE // 2
        self.center_y = grid_y * CELL_SIZE + CELL_SIZE // 2
        # Cell boundaries are streets, so every cell is traversable.
        self.is_road = True
        self.is_location = False


class GridMap:
    """The 8x8 grid of cells that makes up the city."""

    def __init__(self, size=GRID_SIZE, cell_size=CELL_SIZE):
        """Build the map with ``size`` x ``size`` cells.

        Args:
            size: Number of cells along each axis.
            cell_size: Edge length of one cell in map units.
        """
        self.width = size
        self.height = size
        self.cell_size = cell_size
        self.cells = [
            [Cell(gx, gy) for gy in range(size)] for gx in range(size)
        ]

    def cell_at(self, x, y):
        """Return the cell that contains point ``(x, y)``.

        Coordinates outside the map are clamped to the nearest edge cell.
        """
        gx = min(max(int(x) // self.cell_size, 0), self.width - 1)
        gy = min(max(int(y) // self.cell_size, 0), self.height - 1)
        return self.cells[gx][gy]

    def mark_location(self, x, y):
        """Flag the cell containing ``(x, y)`` as holding a restaurant/customer."""
        self.cell_at(x, y).is_location = True


class PathPlanner:
    """Grid-based route planning restricted to streets.

    All routing methods are static so they can be called without state, but
    an instance also owns a :class:`GridMap` describing the city.
    """

    def __init__(self, grid_size=GRID_SIZE, cell_size=CELL_SIZE):
        """Create a planner for a grid of ``grid_size`` x ``grid_size`` cells.

        Args:
            grid_size: Number of cells along each axis.
            cell_size: Edge length of one cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.grid_map = GridMap(grid_size, cell_size)

    @staticmethod
    def snap_value(value):
        """Snap one coordinate to the nearest street intersection value.

        The value is clamped to ``0..800`` first, then rounded to the nearest
        multiple of 100.

        Args:
            value: Raw coordinate (int or float-like).

        Returns:
            Integer multiple of 100 within ``0..800``.
        """
        clamped = min(max(int(value), COORD_MIN), COORD_MAX)
        snapped = (clamped + CELL_SIZE // 2) // CELL_SIZE * CELL_SIZE
        return min(COORD_MAX, snapped)

    @staticmethod
    def snap_point(x, y):
        """Snap a coordinate pair to the nearest intersection.

        Returns:
            Tuple ``(snapped_x, snapped_y)``.
        """
        return PathPlanner.snap_value(x), PathPlanner.snap_value(y)

    @staticmethod
    def is_on_road(x, y):
        """Return True when ``(x, y)`` lies on a street (grid line)."""
        return _in_bounds(x, y) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)

    @staticmethod
    def is_intersection(x, y):
        """Return True when ``(x, y)`` is a street intersection."""
        return _in_bounds(x, y) and x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def cell_index(x, y):
        """Return the ``(grid_x, grid_y)`` cell index containing ``(x, y)``."""
        gx = min(max(int(x) // CELL_SIZE, 0), GRID_SIZE - 1)
        gy = min(max(int(y) // CELL_SIZE, 0), GRID_SIZE - 1)
        return gx, gy

    @staticmethod
    def cell_center(x, y):
        """Return the center point of the cell containing ``(x, y)``.

        Uses ``center = (index // 100) * 100 + 50`` as described in the PRD.
        """
        gx, gy = PathPlanner.cell_index(x, y)
        return gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE + CELL_SIZE // 2

    @staticmethod
    def intersections():
        """Return every street intersection as a list of ``(x, y)`` tuples."""
        return [
            (x, y)
            for x in range(COORD_MIN, COORD_MAX + 1, CELL_SIZE)
            for y in range(COORD_MIN, COORD_MAX + 1, CELL_SIZE)
        ]

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan (street-grid) distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def plan_route(start, target):
        """Plan an axis-aligned street route from ``start`` to ``target``.

        Priority is given to staying on streets:
        * If the start lies on a horizontal street, travel horizontally first,
          then turn onto the vertical street through the target.
        * Otherwise travel vertically first, then horizontally along the
          target's street.

        Straight lines (the target directly above/below/beside the start) are
        produced as a single leg.

        Args:
            start: ``(x, y)`` current position.
            target: ``(x, y)`` destination (normally an intersection).

        Returns:
            List of waypoints ``(x, y)`` after ``start``; the last element is
            ``target``. Empty when already at the target.

        Raises:
            ValueError: If either point lies outside the map.
        """
        sx, sy = start
        tx, ty = target
        if not _in_bounds(sx, sy) or not _in_bounds(tx, ty):
            raise ValueError(f"Route points out of bounds: {start} -> {target}")

        if sy % CELL_SIZE == 0:
            corners = [(tx, sy), (tx, ty)]
        else:
            corners = [(sx, ty), (tx, ty)]

        route = []
        current = (sx, sy)
        for point in corners:
            if point != current:
                route.append(point)
                current = point
        return route

    @staticmethod
    def route_length(start, waypoints):
        """Return the total travelled distance along ``waypoints`` from ``start``."""
        total = 0
        current = start
        for point in waypoints:
            total += PathPlanner.manhattan(current, point)
            current = point
        return total
