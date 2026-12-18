"""Grid-based path planning for the food delivery simulator.

The city is an 800x800 unit map divided into 8x8 cells of 100x100 units.
Streets are the grid lines (coordinates that are multiples of 100).  Riders
move only along streets, using right-angle turns and straight segments.
Restaurants and customers sit on street intersections (the top-left corner
of their grid cell).
"""

import logging
import math

LOGGER = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8 cells per axis
CELL_CENTER_OFFSET = 50


def clamp_coordinate(value):
    """Clamp a coordinate into the valid map range.

    Args:
        value: Numeric coordinate (may be abnormal).

    Returns:
        An integer within ``[0, MAP_SIZE]``.
    """
    return max(0, min(MAP_SIZE, int(value)))


def snap_to_cell(x, y):
    """Convert coordinates to the top-left corner of their grid cell.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        Tuple ``(snapped_x, snapped_y)``.
    """
    snapped_x = (clamp_coordinate(x) // CELL_SIZE) * CELL_SIZE
    snapped_y = (clamp_coordinate(y) // CELL_SIZE) * CELL_SIZE
    return snapped_x, snapped_y


def cell_center(x, y):
    """Return the centre point of the grid cell containing ``(x, y)``.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    col = min(clamp_coordinate(x) // CELL_SIZE, GRID_SIZE - 1)
    row = min(clamp_coordinate(y) // CELL_SIZE, GRID_SIZE - 1)
    return col * CELL_SIZE + CELL_CENTER_OFFSET, row * CELL_SIZE + CELL_CENTER_OFFSET


def is_on_street(x, y):
    """Return True if the point lies on a street (a grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean(a, b):
    """Return the Euclidean distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.
    """
    return math.hypot(a[0] - b[0], a[1] - b[1])


class PathPlanner:
    """Plans street-following routes between points on the grid map.

    Special cases handled:
        * Target directly above/below or in the same row/column: a straight
          single-segment route is produced.
        * General case: a single right-angle turn is chosen so that the
          first leg follows a street the rider is currently on.
        * Multi-destination routes are chained with ``plan_multi``.

    Deadlock/conflict avoidance: riders do not block each other; they may
    share streets and each route is recomputed from the current position,
    so no waiting cycle can form.
    """

    def __init__(self, grid_size=GRID_SIZE):
        """Create a planner for a grid of ``grid_size`` cells per axis.

        Args:
            grid_size: Number of grid cells per axis (default 8).
        """
        self.grid_size = grid_size

    @staticmethod
    def is_straight(start, goal):
        """Return True if start and goal share an x or y coordinate.

        This corresponds to the rider being directly above or below (or
        beside) the target, which is the special straight-line case.

        Args:
            start: Tuple ``(x, y)`` of the origin.
            goal: Tuple ``(x, y)`` of the destination.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    def plan(self, start, goal):
        """Compute waypoints from ``start`` to ``goal`` along streets.

        Args:
            start: Tuple ``(x, y)`` of the current position.
            goal: Tuple ``(x, y)`` of the destination (intersection).

        Returns:
            List of waypoints ending with ``goal``.  Empty if already there.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]
        if sy % CELL_SIZE == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        LOGGER.debug("Planned route %s -> %s via %s", start, goal, corner)
        return [corner, (gx, gy)]

    def plan_multi(self, start, stops):
        """Plan a continuous route through several stops in order.

        Args:
            start: Tuple ``(x, y)`` of the origin.
            stops: Iterable of destination tuples (e.g. restaurant, customer).

        Returns:
            Combined list of waypoints.
        """
        points = []
        current = start
        for stop in stops:
            points.extend(self.plan(current, stop))
            current = stop
        return points

    @staticmethod
    def route_length(start, route):
        """Return the total Manhattan length of a route.

        Args:
            start: Tuple ``(x, y)`` of the origin.
            route: List of waypoint tuples.
        """
        total = 0
        previous = start
        for point in route:
            total += manhattan(previous, point)
            previous = point
        return total

    def estimate_ticks(self, start, route, speed):
        """Estimate the number of ticks needed to follow a route.

        Args:
            start: Tuple ``(x, y)`` of the origin.
            route: List of waypoint tuples.
            speed: Rider speed in units per tick.

        Returns:
            Integer number of ticks (rounded up).
        """
        if speed <= 0:
            return 0
        return math.ceil(self.route_length(start, route) / speed)
