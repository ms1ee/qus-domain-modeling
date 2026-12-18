"""Grid-based path planning for the 800x800 map with an 8x8 cell grid.

Streets are the grid lines located at multiples of 100 units. A point is on
a street when its x or y coordinate is a multiple of 100. Routes are built
from axis-aligned segments only, so riders always travel along streets and
perform right-angle turns at intersections.
"""

import logging

logger = logging.getLogger(__name__)

GRID_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8


def validate_coordinate(value: object) -> int:
    """Validate that a coordinate is an integer within 0-800.

    Args:
        value: Candidate coordinate value.

    Returns:
        The validated integer coordinate.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= GRID_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{GRID_SIZE}")
    return value


def manhattan(a, b) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: Point as ``(x, y)``.
        b: Point as ``(x, y)``.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(start, waypoints) -> int:
    """Return the total length of a route that starts at ``start``.

    Args:
        start: Starting point ``(x, y)``.
        waypoints: Ordered list of points the route passes through.

    Returns:
        Total Manhattan length of all segments.
    """
    total = 0
    previous = start
    for point in waypoints:
        total += manhattan(previous, point)
        previous = point
    return total


def is_on_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when x or y is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def snap_to_street(x: int, y: int):
    """Snap a point that is not on a street onto the nearest vertical street.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        A point ``(x, y)`` that lies on a street.
    """
    if is_on_street(x, y):
        return (x, y)
    snapped = (x + CELL_SIZE // 2) // CELL_SIZE * CELL_SIZE
    snapped = min(max(snapped, 0), GRID_SIZE)
    logger.warning("Point (%s, %s) was off-street; snapped x to %s", x, y, snapped)
    return (snapped, y)


def cell_index(value: int) -> int:
    """Return the grid cell index (0-7) that contains a coordinate.

    Args:
        value: Coordinate in units (0-800).

    Returns:
        Cell index clamped to the grid dimension.
    """
    return min(max(value // CELL_SIZE, 0), GRID_DIM - 1)


def cell_center(value: int) -> int:
    """Return the cell-center coordinate for a coordinate value.

    Implements ``center = (grid // 100) * 100 + 50`` with boundary clamping.

    Args:
        value: Coordinate in units (0-800).

    Returns:
        Center coordinate of the containing cell.
    """
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def access_coordinate(value: int) -> int:
    """Return the street (intersection) coordinate used to reach a cell.

    The top-left corner of the containing cell is used as the access node.

    Args:
        value: Coordinate in units (0-800).

    Returns:
        Street coordinate (multiple of 100).
    """
    return cell_index(value) * CELL_SIZE


class PathPlanner:
    """Computes street-following routes between points on the grid."""

    def plan(self, start, goal) -> list:
        """Plan an L-shaped street route from ``start`` to ``goal``.

        The route prefers continuing along the street the rider is currently
        on. If the rider is on a horizontal street it turns first, otherwise
        it travels along the vertical street first. The goal must be a street
        intersection (multiples of 100 on both axes).

        Args:
            start: Current position ``(x, y)``.
            goal: Destination intersection ``(x, y)``.

        Returns:
            List of waypoints to visit in order, excluding ``start``. An empty
            list means the rider is already at the goal.

        Raises:
            ValueError: If the goal is not a street intersection.
        """
        gx, gy = goal
        if gx % CELL_SIZE != 0 or gy % CELL_SIZE != 0:
            raise ValueError(f"goal {goal} must be a street intersection")
        sx, sy = snap_to_street(int(start[0]), int(start[1]))
        if (sx, sy) == (gx, gy):
            return []
        if sy % CELL_SIZE == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        waypoints = []
        for point in (corner, (gx, gy)):
            if point == (sx, sy):
                continue
            if waypoints and waypoints[-1] == point:
                continue
            waypoints.append(point)
        return waypoints

    @staticmethod
    def is_straight(start, waypoints) -> bool:
        """Return True when the route is a single straight segment.

        This covers the special case where the target is directly above,
        below, left or right of the rider.

        Args:
            start: Starting point.
            waypoints: Planned waypoint list.

        Returns:
            True if the route has at most one segment.
        """
        return len(waypoints) == 1 and (
            waypoints[0][0] == start[0] or waypoints[0][1] == start[1]
        )
