"""Grid-based path planning on the 800x800 map.

The map is an 8x8 grid of 100x100 cells. Streets are the grid lines where
x or y is a multiple of 100. Orders are located at cell centres (50 + 100k).
Routes prefer streets: a rider leaves its current position, joins the street
that faces its destination, travels along streets (only right-angle turns and
straight segments) and finally enters the destination cell from the nearest
street facing the rider. Routes are monotone, so their length equals the
Manhattan distance between the endpoints.
"""

import math

GRID_SIZE = 800
CELL_SIZE = 100


def _dedupe(points):
    """Remove consecutive duplicate points from a list of waypoints.

    Args:
        points: Iterable of (x, y) tuples.

    Returns:
        A new list without consecutive duplicates.
    """
    result = []
    for point in points:
        if not result or result[-1] != point:
            result.append(point)
    return result


class PathPlanner:
    """Stateless helper that computes axis-aligned waypoint routes."""

    @staticmethod
    def snap(value):
        """Return the street line (multiple of 100) of the cell containing value.

        Values equal to 800 are kept on the map border.

        Args:
            value: Integer coordinate in the range 0-800.

        Returns:
            The lower street coordinate of the containing cell.
        """
        value = int(value)
        cell = min(max(value // CELL_SIZE, 0), GRID_SIZE // CELL_SIZE)
        return min(cell * CELL_SIZE, GRID_SIZE)

    @staticmethod
    def toward_street(value, target):
        """Return the street next to ``value`` on the side facing ``target``.

        Args:
            value: Coordinate being moved from.
            target: Coordinate of the other endpoint (must differ from value).

        Returns:
            Street coordinate lying between value and target (inclusive of
            the street that is closest to value on that side).
        """
        value = int(value)
        target = int(target)
        base = min(max(value // CELL_SIZE, 0), GRID_SIZE // CELL_SIZE) * CELL_SIZE
        if target > value:
            return min(base + CELL_SIZE, GRID_SIZE)
        return base

    @staticmethod
    def is_on_street(x, y):
        """Return True when the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True if x or y is aligned with a grid line.
        """
        return int(x) % CELL_SIZE == 0 or int(y) % CELL_SIZE == 0

    @classmethod
    def plan(cls, start, goal):
        """Compute the waypoints from ``start`` to ``goal``.

        Special cases:
            * Same point: no movement.
            * Directly above/below or left/right of the target: straight move.

        General case (street-first, monotone):
            start -> entry street -> entry intersection -> exit intersection
            -> exit street -> goal.

        Args:
            start: (x, y) current position.
            goal: (x, y) target position.

        Returns:
            List of (x, y) waypoints excluding ``start``; the last element is
            ``goal``. Empty if already at the goal.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        # Special case: target directly above/below (or left/right).
        if sx == gx or sy == gy:
            return [(gx, gy)]
        ax = cls.toward_street(sx, gx)
        ay = cls.toward_street(sy, gy)
        bx = cls.toward_street(gx, sx)
        by = cls.toward_street(gy, sy)
        waypoints = [
            (sx, sy),
            (ax, sy),   # reach the vertical street facing the goal
            (ax, ay),   # reach the entry intersection
            (bx, ay),   # travel along the horizontal street
            (bx, by),   # travel along the vertical street
            (gx, by),   # reach the exit street next to the goal
            (gx, gy),   # enter the goal cell
        ]
        return _dedupe(waypoints)[1:]

    @classmethod
    def plan_multi(cls, stops):
        """Build one continuous route through several stops in order.

        Used for multi-destination paths such as rider -> restaurant -> customer.

        Args:
            stops: Sequence of (x, y) points; the first is the start.

        Returns:
            List of waypoints excluding the first stop.
        """
        points = [(int(p[0]), int(p[1])) for p in stops]
        if not points:
            return []
        route = [points[0]]
        for stop in points[1:]:
            route.extend(cls.plan(route[-1], stop))
        return _dedupe(route)[1:]

    @staticmethod
    def path_length(start, route):
        """Return the Manhattan length of a waypoint route.

        Args:
            start: (x, y) starting point.
            route: List of waypoints.

        Returns:
            Total travelled distance in units.
        """
        total = 0
        current = (int(start[0]), int(start[1]))
        for x, y in route:
            total += abs(x - current[0]) + abs(y - current[1])
            current = (x, y)
        return total

    @classmethod
    def route_length(cls, start, goal):
        """Return the planned travel distance between two points.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination.

        Returns:
            Distance in units along the planned route.
        """
        return cls.path_length(start, cls.plan(start, goal))

    @staticmethod
    def estimate_ticks(distance, speed):
        """Estimate the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick.

        Returns:
            Integer number of ticks (rounded up); 0 when speed is not positive.
        """
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
