"""Grid-based path planning for riders on the 800x800 street map.

Every street lies on a grid line ``x = k * 100`` or ``y = k * 100``
(k = 0..8). Routes produced by :class:`PathPlanner` consist of axis-aligned
legs that stay on these streets, with at most one right-angle turn per
leg. Points where both coordinates are multiples of 100 are intersections
and correspond to restaurant and customer locations.
"""

import logging

import config

logger = logging.getLogger(__name__)


def validate_point(x, y, label="point"):
    """Check that *x* and *y* are integers inside the map.

    Args:
        x: X coordinate.
        y: Y coordinate.
        label: Human readable name used in error messages.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If a coordinate is not an int or lies outside 0..800.
    """
    for name, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} {name} must be an integer, got {value!r}")
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(
                f"{label} {name}={value} is outside 0-{config.MAP_SIZE}"
            )
    return x, y


def snap_to_road(x, y):
    """Snap a coordinate pair to the nearest street intersection.

    The result has both coordinates as multiples of ``INTERSECTION_STEP``
    and is clamped to the map bounds.

    Args:
        x: X coordinate (any number).
        y: Y coordinate (any number).

    Returns:
        Tuple ``(x, y)`` of ints located on an intersection.
    """
    step = config.INTERSECTION_STEP
    sx = int(x / step + 0.5) * step
    sy = int(y / step + 0.5) * step
    sx = min(max(sx, 0), config.MAP_SIZE)
    sy = min(max(sy, 0), config.MAP_SIZE)
    return sx, sy


def is_on_road(x, y):
    """Return True when the point lies on a street inside the map.

    Args:
        x: X coordinate.
        y: Y coordinate.
    """
    step = config.INTERSECTION_STEP
    inside = 0 <= x <= config.MAP_SIZE and 0 <= y <= config.MAP_SIZE
    return inside and (x % step == 0 or y % step == 0)


def intersections():
    """Return every intersection point of the grid as a list of tuples."""
    step = config.INTERSECTION_STEP
    count = config.GRID_CELLS + 1
    return [(i * step, j * step) for i in range(count) for j in range(count)]


def manhattan(a, b):
    """Return the Manhattan distance between points *a* and *b*.

    On the street grid this equals the length of the shortest route.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_straight(a, b):
    """Return True when *a* and *b* share an x or y coordinate.

    Such a target is directly above, below, left or right of the start and
    is reached with a single straight leg (a special case).
    """
    return a != b and (a[0] == b[0] or a[1] == b[1])


class PathPlanner:
    """Plan axis-aligned routes along the street grid.

    Attributes:
        prefer_horizontal: When both single-corner routes are valid, decide
            whether to travel horizontally first. Riders use different
            preferences so that they tend to spread across different
            streets, which reduces path conflicts and deadlocks.
    """

    def __init__(self, prefer_horizontal=True):
        """Create a planner.

        Args:
            prefer_horizontal: Default turn preference.
        """
        self.prefer_horizontal = prefer_horizontal

    def plan(self, start, goal, prefer_horizontal=None):
        """Return the waypoints from *start* to *goal* along streets.

        The returned list excludes *start* and ends with *goal*. A straight
        target is reached with one leg; otherwise a single right-angle turn
        is used.

        Args:
            start: ``(x, y)`` current position (may be mid-street).
            goal: ``(x, y)`` destination on an intersection.
            prefer_horizontal: Optional override of the turn preference.

        Returns:
            List of ``(x, y)`` waypoints; empty if already at *goal*.
        """
        prefer = self.prefer_horizontal if prefer_horizontal is None else prefer_horizontal
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]

        step = config.INTERSECTION_STEP
        corner_h = (gx, sy)  # horizontal leg along y=sy, then vertical along x=gx
        corner_v = (sx, gy)  # vertical leg along x=sx, then horizontal along y=gy
        options = [(corner_h, sy % step == 0), (corner_v, sx % step == 0)]
        if not prefer:
            options.reverse()
        for corner, usable in options:
            if usable:
                return [corner, (gx, gy)]
        logger.warning("no street corner between %s and %s", start, goal)
        return [corner_h, (gx, gy)]

    def plan_multi(self, start, goals):
        """Plan a continuous route through several destinations in order.

        Destinations are visited in the given order (for example restaurant
        then customer). Consecutive duplicates produce no legs.

        Args:
            start: ``(x, y)`` starting position.
            goals: Iterable of ``(x, y)`` destinations.

        Returns:
            Concatenated list of waypoints excluding *start*.
        """
        waypoints = []
        current = start
        for goal in goals:
            waypoints.extend(self.plan(current, goal))
            current = goal
        return waypoints

    @staticmethod
    def path_length(start, waypoints):
        """Return the total street length of a route.

        Args:
            start: ``(x, y)`` starting position.
            waypoints: Route returned by :meth:`plan` or :meth:`plan_multi`.
        """
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total
