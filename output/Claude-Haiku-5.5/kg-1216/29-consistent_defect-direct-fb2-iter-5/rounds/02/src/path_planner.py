"""Grid-based path planning for the 800x800 dispatch map.

The map is divided into 100x100 cells. Points whose x or y coordinate is a
multiple of 100 lie on streets. Restaurant and customer locations are the
intersections (both coordinates multiples of 100). Routes therefore always
travel along streets using right-angle turns.
"""

import logging

logger = logging.getLogger(__name__)

GRID_SIZE = 100
MAP_SIZE = 800
DENSIFY_STEP = 50


def clamp(value, low, high):
    """Clamp ``value`` into the closed interval ``[low, high]``."""
    return max(low, min(high, value))


def snap_to_grid(x, y):
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values outside the map are clamped to ``[0, MAP_SIZE]`` first, so an
    abnormal input never produces a point outside the map.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(gx, gy)`` of integers, both multiples of ``GRID_SIZE``.
    """
    gx = clamp(int(x), 0, MAP_SIZE)
    gy = clamp(int(y), 0, MAP_SIZE)
    return (gx // GRID_SIZE * GRID_SIZE, gy // GRID_SIZE * GRID_SIZE)


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans axis-aligned, street-following routes between grid intersections."""

    def __init__(self, grid_size=GRID_SIZE, map_size=MAP_SIZE):
        """Create a planner.

        Args:
            grid_size: Side length of one grid cell in map units.
            map_size: Side length of the whole map in map units.
        """
        self.grid_size = grid_size
        self.map_size = map_size

    def is_on_street(self, point):
        """Return True if ``point`` lies on a street (grid line)."""
        x, y = point
        return x % self.grid_size == 0 or y % self.grid_size == 0

    def plan_route(self, start, goal, occupied=None):
        """Plan a street route from ``start`` to ``goal``.

        The route is returned as a list of waypoints that excludes ``start``
        and ends with ``goal``. Two L-shaped candidates are considered:
        horizontal-first and vertical-first. The planner prefers a candidate
        whose corner is not currently occupied by another rider, which helps
        avoid path conflicts and deadlocks. If both corners are occupied the
        horizontal-first route is used; riders may then share a corner, which
        never blocks movement in this simulator.

        A rider directly above or below (or beside) the goal gets a straight
        single-waypoint route.

        Args:
            start: ``(x, y)`` start intersection.
            goal: ``(x, y)`` goal intersection.
            occupied: Optional iterable of ``(x, y)`` points to avoid as corners.

        Returns:
            List of ``(x, y)`` waypoints. Empty if ``start == goal``.
        """
        start = tuple(start)
        goal = tuple(goal)
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]

        occupied = set(occupied or ())
        horizontal_first = (goal[0], start[1])
        vertical_first = (start[0], goal[1])
        for corner in (horizontal_first, vertical_first):
            if corner not in occupied:
                return [corner, goal]
        logger.debug("Both corners occupied between %s and %s", start, goal)
        return [horizontal_first, goal]

    def densify(self, start, waypoints, step=DENSIFY_STEP):
        """Expand waypoints into points spaced ``step`` units apart.

        Used for drawing routes on the ASCII map.

        Args:
            start: ``(x, y)`` starting point.
            waypoints: Route waypoints as returned by :meth:`plan_route`.
            step: Spacing between generated points.

        Returns:
            List of ``(x, y)`` points starting with ``start``.
        """
        current = tuple(start)
        points = [current]
        for target in waypoints:
            target = tuple(target)
            while current != target:
                dx = target[0] - current[0]
                dy = target[1] - current[1]
                if dx != 0:
                    s = min(step, abs(dx))
                    current = (current[0] + (s if dx > 0 else -s), current[1])
                else:
                    s = min(step, abs(dy))
                    current = (current[0], current[1] + (s if dy > 0 else -s))
                points.append(current)
        return points

    def path_length(self, start, waypoints):
        """Return the total Manhattan length of a route."""
        total = 0
        current = tuple(start)
        for target in waypoints:
            total += manhattan(current, target)
            current = tuple(target)
        return total
