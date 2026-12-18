"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Points whose x or y coordinate is a multiple of 100 lie on streets
(grid lines). Restaurant and customer locations are snapped to intersections
(both coordinates multiples of 100). Riders that start at a cell centre first
step onto the nearest street, then move along streets using right-angle turns.
"""

import logging
import math
import random

logger = logging.getLogger(__name__)

GRID_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = GRID_SIZE // CELL_SIZE
SUB_STEP = 50
DEFAULT_MAX_SEARCH_DEPTH = 64


def is_road(x, y):
    """Return True if the point (x, y) lies on a street (grid line).

    Args:
        x: X coordinate (int).
        y: Y coordinate (int).

    Returns:
        True when x or y is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_intersection(x, y):
    """Return True if (x, y) is a street intersection (location point)."""
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def snap_to_grid_line(value):
    """Snap a coordinate to the nearest grid line and clamp to the map.

    Args:
        value: Raw coordinate value (int or float).

    Returns:
        An integer multiple of 100 within the range 0-800.
    """
    snapped = ((int(round(value)) + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return max(0, min(GRID_SIZE, snapped))


def cell_index(value):
    """Return the grid cell index (0-7) that contains a coordinate value."""
    return min(max(int(value), 0) // CELL_SIZE, GRID_CELLS - 1)


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple (x, y).
        b: Tuple (x, y).

    Returns:
        Sum of absolute coordinate differences as an int.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


ROAD_POINTS = tuple(
    (x, y)
    for x in range(0, GRID_SIZE + 1, SUB_STEP)
    for y in range(0, GRID_SIZE + 1, SUB_STEP)
    if is_road(x, y)
)


def random_road_point(rng=None):
    """Pick a random point lying on a road.

    Args:
        rng: Optional random generator object exposing ``choice``.

    Returns:
        Tuple (x, y) of integers on a street.
    """
    chooser = rng if rng is not None else random
    return chooser.choice(ROAD_POINTS)


class PathPlanner:
    """Computes street-following routes and per-tick movement.

    Attributes:
        max_search_depth (int): Upper bound on movement iterations per tick,
            used as a safety guard against infinite loops.
    """

    def __init__(self, max_search_depth=DEFAULT_MAX_SEARCH_DEPTH):
        """Create a planner.

        Args:
            max_search_depth: Maximum number of path segments processed
                per movement call.
        """
        self.max_search_depth = max_search_depth

    def next_position(self, x, y, tx, ty, step):
        """Advance from (x, y) toward (tx, ty) by at most ``step`` units.

        A point that is inside a cell (on no street) first moves horizontally
        onto the nearest vertical street. After that, movement stays on
        streets: on a horizontal street the rider moves horizontally, on a
        vertical street it moves vertically. Right-angle turns happen at
        intersections.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate (a grid line value).
            ty: Target Y coordinate (a grid line value).
            step: Maximum distance to travel this tick (positive int).

        Returns:
            Tuple (new_x, new_y).
        """
        remaining = step
        for _ in range(self.max_search_depth):
            if remaining <= 0 or (x, y) == (tx, ty):
                break
            if x % CELL_SIZE != 0 and y % CELL_SIZE != 0:
                nx = snap_to_grid_line(x)
                move = min(remaining, abs(nx - x))
                x += _sign(nx - x) * move
            elif y % CELL_SIZE == 0 and x != tx:
                move = min(remaining, abs(tx - x))
                x += _sign(tx - x) * move
            elif x % CELL_SIZE == 0 and y != ty:
                move = min(remaining, abs(ty - y))
                y += _sign(ty - y) * move
            else:
                logger.debug("Point (%s, %s) cannot be advanced.", x, y)
                break
            remaining -= move
        return x, y

    def plan_route(self, start, goal):
        """Compute the street route between two points.

        If the start lies inside a cell, the first waypoint is the nearest
        point on a vertical street. Straight segments are followed when start
        and goal share a row or column.

        Args:
            start: Tuple (x, y) of the starting point.
            goal: Tuple (x, y) of the destination.

        Returns:
            List of (x, y) waypoints beginning with ``start`` and ending
            with ``goal``.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        points = [(sx, sy)]
        if sx % CELL_SIZE != 0 and sy % CELL_SIZE != 0:
            sx = snap_to_grid_line(sx)
            points.append((sx, sy))
        if sx == gx or sy == gy:
            points.append((gx, gy))
        elif sy % CELL_SIZE == 0:
            points.extend([(gx, sy), (gx, gy)])
        else:
            points.extend([(sx, gy), (gx, gy)])
        deduped = [points[0]]
        for point in points[1:]:
            if point != deduped[-1]:
                deduped.append(point)
        return deduped

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a waypoint list.

        Args:
            points: List of (x, y) waypoints.

        Returns:
            Total distance in units (float).
        """
        total = 0.0
        for a, b in zip(points, points[1:]):
            total += manhattan(a, b)
        return float(total)

    def route_distance(self, start, goal):
        """Return the street distance between two points as a float."""
        return float(manhattan(start, goal))

    def estimate_ticks(self, points, speed):
        """Estimate the number of ticks needed to traverse a route.

        Args:
            points: List of (x, y) waypoints.
            speed: Rider speed in units per tick (positive int).

        Returns:
            Ceiling of route length divided by speed.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(self.route_length(points) / speed))
