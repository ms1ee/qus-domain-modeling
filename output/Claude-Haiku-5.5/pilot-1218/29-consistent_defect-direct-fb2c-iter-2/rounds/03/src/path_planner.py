"""Grid-based path planning that prefers travelling along streets.

Streets are the grid lines where x or y is a multiple of the cell size.
A rider that starts off the streets first moves along x to the nearest
street line, then always keeps at least one coordinate on a street. It
moves along a single axis at a time, which produces right-angle turns and
straight-line movement. Special cases (target directly above or below the
rider) reduce to a straight move on one axis.
"""

import math

from config import CONFIG


class PathPlanner:
    """Pathfinding helper for riders on the street grid."""

    @staticmethod
    def manhattan(point_a, point_b):
        """Return the Manhattan distance between two points.

        Args:
            point_a: (x, y) tuple.
            point_b: (x, y) tuple.

        Returns:
            Integer Manhattan distance.
        """
        return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])

    @staticmethod
    def is_street_point(x, y):
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Boolean indicating whether the point is on a street.
        """
        cell = CONFIG["cell_size"]
        return x % cell == 0 or y % cell == 0

    @staticmethod
    def nearest_street_x(x):
        """Return the nearest street line (multiple of the cell size) to x.

        Args:
            x: Coordinate value.

        Returns:
            The nearest multiple of the cell size (ties round up).
        """
        cell = CONFIG["cell_size"]
        return ((x + cell // 2) // cell) * cell

    @classmethod
    def advance(cls, x, y, target_x, target_y, budget):
        """Move from a position toward a target using at most ``budget`` units.

        If the rider is off the streets, it first moves along x to the nearest
        street line. Once on a street, it moves along x first when on a
        horizontal street (or when the target row is reached), otherwise along y.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            target_x: Target X coordinate.
            target_y: Target Y coordinate.
            budget: Maximum distance (units) that may be travelled.

        Returns:
            Tuple (new_x, new_y, used) where ``used`` is the distance travelled.
        """
        cell = CONFIG["cell_size"]
        used = 0
        while budget > 0 and (x, y) != (target_x, target_y):
            if not cls.is_street_point(x, y):
                snap = cls.nearest_street_x(x)
                step = min(budget, abs(snap - x))
                x += step if snap > x else -step
            elif x != target_x and (y % cell == 0 or y == target_y):
                step = min(budget, abs(target_x - x))
                x += step if target_x > x else -step
            else:
                step = min(budget, abs(target_y - y))
                y += step if target_y > y else -step
            budget -= step
            used += step
        return x, y, used

    @classmethod
    def route(cls, start, target):
        """Compute the street route (waypoints) between two points.

        The route optionally starts with a move to the nearest street line,
        then is an L-shape: it follows the street the rider is on and turns
        once at the corner to reach the target.

        Args:
            start: (x, y) starting point.
            target: (x, y) destination point.

        Returns:
            List of (x, y) waypoints beginning with ``start``.
        """
        cell = CONFIG["cell_size"]
        start_x, start_y = start
        target_x, target_y = target
        points = [(start_x, start_y)]
        if not cls.is_street_point(start_x, start_y):
            start_x = cls.nearest_street_x(start_x)
            points.append((start_x, start_y))
        if start_y % cell == 0:
            corner = (target_x, start_y)
        else:
            corner = (start_x, target_y)
        for point in (corner, (target_x, target_y)):
            if point != points[-1]:
                points.append(point)
        return points

    @staticmethod
    def travel_ticks(distance, speed):
        """Return the number of ticks needed to cover a distance.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick (must be positive).

        Returns:
            Integer number of ticks (rounded up).
        """
        if distance <= 0:
            return 0
        return math.ceil(distance / speed)
