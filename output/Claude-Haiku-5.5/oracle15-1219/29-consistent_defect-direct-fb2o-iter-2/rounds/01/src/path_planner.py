"""Grid-based path planning for the food delivery simulator.

The city is an 8x8 grid of 100x100 cells on an 800x800 map. Streets run along
every grid line, i.e. every point whose x or y coordinate is a multiple of the
cell size. Restaurants and customers sit on intersections (both coordinates
are multiples of the cell size).
"""

import logging

from settings import CELL_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)


def clamp(value, low, high):
    """Clamp ``value`` into the closed interval ``[low, high]``."""
    return max(low, min(high, value))


def snap_to_grid_point(x, y, cell_size=CELL_SIZE, map_size=MAP_SIZE):
    """Convert input coordinates to the top-left corner of their grid cell.

    Args:
        x: Input x coordinate.
        y: Input y coordinate.
        cell_size: Size of one grid cell.
        map_size: Size of the map (coordinates are clamped to it).

    Returns:
        tuple[int, int]: Snapped ``(x, y)`` point.
    """
    sx = clamp((int(x) // cell_size) * cell_size, 0, map_size)
    sy = clamp((int(y) // cell_size) * cell_size, 0, map_size)
    return sx, sy


def manhattan(a, b):
    """Return the Manhattan (street) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans axis-aligned routes that follow the street grid.

    Routes are lists of waypoints (corners and the goal). The rider walks the
    waypoints in order. Straight routes (target directly above, below, or on
    the same street) need only one waypoint. Otherwise the planner prefers to
    keep the rider on the street it is currently on and turns at the nearest
    valid intersection, so that the route always follows streets.
    """

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a planner for a square map.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one grid cell in units.

        Raises:
            ValueError: If the sizes are inconsistent.
        """
        if cell_size <= 0 or map_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size

    def in_bounds(self, point):
        """Return True if ``point`` lies inside the map."""
        x, y = point
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_on_street(self, point):
        """Return True if ``point`` lies on a street (a grid line)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, point):
        """Return True if ``point`` is a street intersection."""
        x, y = point
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def cell_of(self, point):
        """Return the zero-based ``(column, row)`` of the cell containing ``point``."""
        grid = self.map_size // self.cell_size
        col = clamp(point[0] // self.cell_size, 0, grid - 1)
        row = clamp(point[1] // self.cell_size, 0, grid - 1)
        return col, row

    def plan_route(self, start, goal):
        """Compute street-following waypoints from ``start`` to ``goal``.

        Special cases:
            * start == goal: empty route.
            * target directly above/below or on the same street: straight line.
            * start on a horizontal street: move along it, then turn.
            * start on a vertical street: move along it, then turn.

        Args:
            start: ``(x, y)`` current position.
            goal: ``(x, y)`` target position (normally an intersection).

        Returns:
            list[tuple[int, int]]: Waypoints after ``start``; the last one is ``goal``.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]
        c = self.cell_size
        if sy % c == 0:
            corner = (gx, sy)
        elif sx % c == 0:
            corner = (sx, gy)
        else:
            logger.warning("Start %s is off the street grid; routing via %s.", start, (gx, sy))
            corner = (gx, sy)
        return [corner, (gx, gy)]

    @staticmethod
    def route_length(start, waypoints):
        """Return the total street length of a route starting at ``start``."""
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total
