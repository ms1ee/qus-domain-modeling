"""Grid-based path planning for riders on the 8x8 street grid.

The map is 800x800 units divided into 100x100 cells. Grid lines (x or y
values that are multiples of 100) are streets. Restaurants and customers
normally sit on street intersections. Riders move along streets: they
prefer to stay on a grid line and turn only at intersections, and they
always stop exactly on their target, even if the target is off-grid.

Riders do not block each other, so the planner cannot create deadlocks
between riders sharing a street.
"""

import math

MAP_SIZE = 800
GRID_UNIT = 100
COORD_MIN = 0
COORD_MAX_INPUT = 1000


def snap_to_grid(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    The value is clamped to the map range 0-800 before conversion, so
    abnormal inputs are handled gracefully.

    Args:
        value: Raw coordinate.

    Returns:
        The grid coordinate (a multiple of 100 within 0-800).
    """
    clamped = min(max(int(value), COORD_MIN), MAP_SIZE)
    return (clamped // GRID_UNIT) * GRID_UNIT


def snap_point(x: int, y: int) -> tuple:
    """Snap an ``(x, y)`` point to its grid intersection.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(grid_x, grid_y)``.
    """
    return snap_to_grid(x), snap_to_grid(y)


class PathPlanner:
    """Pathfinding helper that enforces street-aligned movement."""

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            True when both coordinates lie on grid lines.
        """
        return x % GRID_UNIT == 0 and y % GRID_UNIT == 0

    @staticmethod
    def next_boundary(pos: int, direction: int) -> int:
        """Return the next grid line reached from ``pos`` in ``direction``.

        Args:
            pos: Current coordinate along one axis.
            direction: ``1`` for increasing, ``-1`` for decreasing.

        Returns:
            The next grid line coordinate in the given direction.
        """
        if direction > 0:
            return (pos // GRID_UNIT + 1) * GRID_UNIT
        if pos % GRID_UNIT == 0:
            return pos - GRID_UNIT
        return (pos // GRID_UNIT) * GRID_UNIT

    @classmethod
    def step(cls, x: int, y: int, tx: int, ty: int, speed: int) -> tuple:
        """Advance a rider by up to ``speed`` units toward a target.

        Movement rules:

        * A rider on a horizontal street (y on a grid line) moves
          horizontally while x differs from the target x.
        * A rider on a vertical street (x on a grid line) moves vertically
          while y differs from the target y. This covers the case of being
          directly above or below the target.
        * At an intersection the rider prefers the horizontal street, then
          turns vertically once x matches the target.
        * The rider never overshoots the target: it stops exactly on the
          target coordinate, even when the target is off-grid.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance to travel in this tick.

        Returns:
            Tuple ``(new_x, new_y)`` after the movement.
        """
        remaining = int(speed)
        while remaining > 0 and (x, y) != (tx, ty):
            if x != tx and y % GRID_UNIT == 0:
                axis = "x"
            elif y != ty and x % GRID_UNIT == 0:
                axis = "y"
            elif x != tx:
                axis = "x"
            else:
                axis = "y"

            if axis == "x":
                direction = 1 if tx > x else -1
                limit = cls._limit(x, tx, direction)
                move = min(remaining, abs(limit - x))
                x += direction * move
            else:
                direction = 1 if ty > y else -1
                limit = cls._limit(y, ty, direction)
                move = min(remaining, abs(limit - y))
                y += direction * move
            remaining -= move
        return x, y

    @classmethod
    def _limit(cls, pos: int, target: int, direction: int) -> int:
        """Return the furthest point reachable on one axis in one segment.

        The limit is the target itself when it lies before the next grid
        line, otherwise the next grid line.

        Args:
            pos: Current coordinate on the axis.
            target: Target coordinate on the axis.
            direction: ``1`` or ``-1`` movement direction.

        Returns:
            The coordinate at which this segment ends.
        """
        boundary = cls.next_boundary(pos, direction)
        if abs(target - pos) <= abs(boundary - pos):
            return target
        return boundary

    @staticmethod
    def plan_route(sx: int, sy: int, tx: int, ty: int) -> list:
        """Build a street-following waypoint list from start to target.

        The route goes horizontally first and then vertically (L-shaped).

        Args:
            sx: Start x coordinate.
            sy: Start y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.

        Returns:
            List of ``(x, y)`` waypoints beginning with the start point.
        """
        points = [(sx, sy)]
        corner = (tx, sy)
        if corner != points[-1]:
            points.append(corner)
        if (tx, ty) != points[-1]:
            points.append((tx, ty))
        return points

    @staticmethod
    def route_length(points: list) -> int:
        """Return the total street length of a waypoint list.

        Args:
            points: List of ``(x, y)`` waypoints.

        Returns:
            Sum of Manhattan segment lengths.
        """
        total = 0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Estimate the number of ticks needed to cover a distance.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick.

        Returns:
            Rounded-up number of ticks, or 0 if speed is not positive.
        """
        if speed <= 0:
            return 0
        return math.ceil(distance / speed)
