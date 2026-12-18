"""Grid-based path planning for the 800x800 dispatch map.

The map is an 8x8 grid of 100x100 unit cells. Streets lie on the grid lines
(coordinates that are multiples of 100). Order locations are converted to
cell centers (coordinate % 100 == 50). Routes are axis-aligned polylines:
either a straight line (when the rider is directly above or below the target)
or an L-shaped path whose corner is chosen to lie on a street where possible.
"""

import math
from dataclasses import dataclass, field

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
MAP_STEP = 50  # resolution used when expanding routes for rendering


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered list of (x, y) corner/target points. The start point
            is not included.
        total_distance: Total Manhattan length of the route in map units.
        estimated_ticks: Estimated number of ticks needed to travel the route.
        straight: True when the route is a special straight-line case
            (target directly above or below the start).
    """

    waypoints: list = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0
    straight: bool = False


def cell_index(value: int) -> int:
    """Return the grid cell index (0-7) for a map coordinate.

    Coordinates equal to 800 (the map edge) are clamped into the last cell.
    """
    index = value // CELL_SIZE
    return min(max(index, 0), GRID_DIM - 1)


def cell_center(x: int, y: int) -> tuple:
    """Convert a map coordinate pair into the center of its grid cell.

    Implements center = (grid // 100) * 100 + 50 for each axis.
    """
    return (
        cell_index(x) * CELL_SIZE + CELL_SIZE // 2,
        cell_index(y) * CELL_SIZE + CELL_SIZE // 2,
    )


def is_street_x(x: int) -> bool:
    """Return True if a vertical street line lies at x."""
    return x % CELL_SIZE == 0


def is_street_y(y: int) -> bool:
    """Return True if a horizontal street line lies at y."""
    return y % CELL_SIZE == 0


def manhattan(a: tuple, b: tuple) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def route_length(start: tuple, waypoints: list) -> float:
    """Return the total Manhattan length of a chain of waypoints from start."""
    total = 0
    current = start
    for point in waypoints:
        total += manhattan(current, point)
        current = point
    return float(total)


def expand_path(start: tuple, waypoints: list, step: int = MAP_STEP) -> list:
    """Expand a waypoint chain into dense points spaced at most `step` apart.

    Used for drawing routes on the ASCII map. The start point is included as
    the first element.
    """
    points = [tuple(start)]
    cx, cy = start
    for tx, ty in waypoints:
        while (cx, cy) != (tx, ty):
            if cx != tx:
                delta = min(step, abs(tx - cx))
                cx += delta if tx > cx else -delta
            else:
                delta = min(step, abs(ty - cy))
                cy += delta if ty > cy else -delta
            points.append((cx, cy))
    return points


class PathPlanner:
    """Plans axis-aligned routes on the street grid."""

    def __init__(self, prioritize_streets: bool = True):
        """Create a planner.

        Args:
            prioritize_streets: When True, the L-shaped corner is chosen so that
                as many legs as possible run along street lines.
        """
        self.prioritize_streets = prioritize_streets

    def plan(self, start: tuple, goal: tuple) -> Route:
        """Plan a route from start to goal.

        Special cases:
            * start == goal: empty route.
            * same x or same y (directly above/below/beside): straight line,
              flagged with ``straight=True``.
            * otherwise: L-shaped route. The corner is selected to put legs on
              streets when ``prioritize_streets`` is enabled; ties prefer the
              horizontal-first route.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.

        Returns:
            A Route object describing the path.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return Route(waypoints=[], total_distance=0.0, estimated_ticks=0, straight=False)

        if sx == gx or sy == gy:
            waypoints = [(gx, gy)]
            straight = True
        else:
            corner_a = (gx, sy)  # horizontal leg first
            corner_b = (sx, gy)  # vertical leg first
            if self.prioritize_streets:
                score_a = int(is_street_y(sy)) + int(is_street_x(gx))
                score_b = int(is_street_x(sx)) + int(is_street_y(gy))
            else:
                score_a, score_b = 1, 0
            corner = corner_b if score_b > score_a else corner_a
            waypoints = [corner, (gx, gy)]
            straight = False

        return Route(
            waypoints=waypoints,
            total_distance=route_length(start, waypoints),
            estimated_ticks=0,
            straight=straight,
        )

    @staticmethod
    def estimate_ticks(distance: float, speed: int) -> int:
        """Return the number of ticks needed to cover distance at speed units/tick."""
        if distance <= 0 or speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
