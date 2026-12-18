"""Grid-based path planning for the 8x8 food delivery map.

The map is 800x800 units divided into 100x100 cells. Streets lie on the grid
lines (coordinates that are multiples of 100). Restaurant and customer points
are always snapped to grid intersections. Routes are axis-aligned, right-angle
paths that travel along streets.
"""

import logging
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 x 8 cells
MIN_COORD = 0
MAX_COORD = MAP_SIZE
DISPLAY_STEP = 50  # one ASCII character represents 50 units
TRACE_STEP = 10    # sampling step used when tracing routes on the map


def is_integer(value: object) -> bool:
    """Return True if ``value`` is an int (bool excluded)."""
    return isinstance(value, int) and not isinstance(value, bool)


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that a coordinate is an integer within the map range.

    Args:
        value: Value to validate.
        name: Human-readable name used in error messages.

    Returns:
        The validated integer value.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if not is_integer(value):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"{name} must be between {MIN_COORD} and {MAX_COORD}, got {value}"
        )
    return value


def snap_to_grid(value: int) -> int:
    """Return the top-left grid line of the cell containing ``value``.

    Args:
        value: Coordinate in units.

    Returns:
        ``(value // 100) * 100``.
    """
    return (value // CELL_SIZE) * CELL_SIZE


def to_grid_point(x: int, y: int) -> Point:
    """Validate and convert raw coordinates into a grid point.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Tuple ``(grid_x, grid_y)`` snapped to the top-left cell corner.

    Raises:
        ValueError: If a coordinate is invalid.
    """
    vx = validate_coordinate(x, "x")
    vy = validate_coordinate(y, "y")
    return snap_to_grid(vx), snap_to_grid(vy)


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_on_street(point: Sequence[int]) -> bool:
    """Return True if the point lies on a street (a grid line)."""
    x, y = point
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def _sign(value: int) -> int:
    """Return -1, 0 or 1 depending on the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Computes street-following routes between grid points."""

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True if the goal is directly above/below or left/right.

        This is the special case where the route is a single straight line.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def plan(start: Point, goal: Point) -> List[Point]:
        """Plan a right-angle street route from ``start`` to ``goal``.

        The returned list contains the waypoints after ``start`` (the last
        element is ``goal``). Each segment between consecutive points is
        axis-aligned and lies on a street whenever the start is on a street.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            Ordered list of waypoints; empty if already at the goal.
        """
        if start == goal:
            return []
        if PathPlanner.is_straight(start, goal):
            return [goal]
        sx, sy = start
        gx, gy = goal
        if sx % CELL_SIZE == 0:
            corner = (sx, gy)  # travel along the vertical street x = sx first
        elif sy % CELL_SIZE == 0:
            corner = (gx, sy)  # travel along the horizontal street y = sy first
        else:
            logger.warning("Start %s is not on a street; using fallback corner", start)
            corner = (sx, gy)
        return [corner, goal]

    @staticmethod
    def plan_route(start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Concatenated waypoint list.
        """
        waypoints: List[Point] = []
        current = start
        for stop in stops:
            waypoints.extend(PathPlanner.plan(current, stop))
            current = stop
        return waypoints

    @staticmethod
    def path_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total

    @staticmethod
    def trace_points(start: Point, waypoints: Sequence[Point],
                     step: int = TRACE_STEP) -> List[Point]:
        """Sample points along a route for map rendering.

        Args:
            start: Starting position.
            waypoints: Route waypoints.
            step: Sampling distance in units.

        Returns:
            List of sampled points (including the waypoints).
        """
        points: List[Point] = [start]
        current = start
        for target in waypoints:
            dx = target[0] - current[0]
            dy = target[1] - current[1]
            dist = abs(dx) + abs(dy)
            if dist == 0:
                continue
            ux, uy = _sign(dx), _sign(dy)
            k = step
            while k < dist:
                points.append((current[0] + ux * k, current[1] + uy * k))
                k += step
            points.append(target)
            current = target
        return points
