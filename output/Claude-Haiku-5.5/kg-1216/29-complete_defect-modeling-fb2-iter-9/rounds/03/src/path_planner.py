"""Grid-based path planning for the 8x8 delivery map.

The map is an 800x800 coordinate plane divided into 8x8 cells of 100x100
units. Every restaurant and customer location is converted to the centre
point of its cell. Riders travel along axis-aligned streets between these
centre points, preferring horizontal-first L-shaped paths and avoiding
corners already occupied by other riders when possible.
"""

import logging
import math

import globalvar

logger = logging.getLogger("dispatch.path")


def _grid_settings():
    """Return the (cell_size, grid_dimension) pair from the configuration."""
    cfg = globalvar.get_value("config")
    return int(cfg["cell_size"]), int(cfg["grid_dimension"])


def cell_index(x, y):
    """Map a coordinate to its grid cell as (row, col).

    Coordinates outside the map are clamped to the nearest border cell.

    Args:
        x: Horizontal coordinate (0-800).
        y: Vertical coordinate (0-800).

    Returns:
        Tuple (row, col) with 0 <= row, col < grid_dimension.
    """
    cell, dim = _grid_settings()
    row = min(max(int(y) // cell, 0), dim - 1)
    col = min(max(int(x) // cell, 0), dim - 1)
    return row, col


def to_cell_center(x, y):
    """Convert a coordinate into the centre point of its grid cell.

    Uses center = (grid // 100) * 100 + 50 for each axis.

    Args:
        x: Horizontal coordinate (0-800).
        y: Vertical coordinate (0-800).

    Returns:
        Tuple (center_x, center_y) of integers.
    """
    cell, _ = _grid_settings()
    row, col = cell_index(x, y)
    return col * cell + cell // 2, row * cell + cell // 2


class PathPlanner:
    """Computes axis-aligned, street-following routes on the grid."""

    def __init__(self):
        """Read grid parameters from the global configuration."""
        self.cell_size, self.grid_dimension = _grid_settings()

    def plan_route(self, start, goal, occupied=None):
        """Plan a route from ``start`` to ``goal``.

        Special case: when the goal is directly above or below the start
        (same x), the rider moves in a straight line. Otherwise the route is
        an L-shape with a right-angle turn. The horizontal-first corner is
        preferred; if it is occupied by another rider the vertical-first
        corner is used instead, which helps avoid path conflicts.

        Args:
            start: (x, y) current position.
            goal: (x, y) destination.
            occupied: Optional set of (x, y) positions held by other riders.

        Returns:
            List of waypoints (x, y) after ``start``, ending with ``goal``.
            Empty list if already at the goal.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]
        occupied = occupied or set()
        horizontal_corner = (gx, sy)
        vertical_corner = (sx, gy)
        if horizontal_corner in occupied and vertical_corner not in occupied:
            corner = vertical_corner
            logger.debug("Route corner rerouted to avoid conflict at %s", corner)
        else:
            corner = horizontal_corner
        return [corner, (gx, gy)]

    def plan_multi_destination(self, start, stops, occupied=None):
        """Plan one continuous route through several stops in order.

        Args:
            start: (x, y) starting position.
            stops: Iterable of (x, y) destinations visited in order.
            occupied: Optional set of positions held by other riders.

        Returns:
            List of waypoints after ``start`` covering every stop.
        """
        points = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            segment = self.plan_route(current, stop, occupied)
            points.extend(segment)
            current = (int(stop[0]), int(stop[1]))
        return points

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a polyline.

        Args:
            points: Ordered list of (x, y) points, first element being the start.

        Returns:
            Integer total distance in map units.
        """
        total = 0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total

    @staticmethod
    def estimate_ticks(distance, speed):
        """Estimate the number of ticks needed to cover a distance.

        Args:
            distance: Total distance in map units.
            speed: Rider speed in units per tick.

        Returns:
            Integer number of ticks (0 if speed is not positive).
        """
        if speed <= 0:
            return 0
        return int(math.ceil(distance / float(speed)))
