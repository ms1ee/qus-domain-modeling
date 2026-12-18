"""Grid-based path planning for riders.

Routes are axis-aligned (Manhattan) polylines. The planner prefers travelling
along streets (grid lines) and uses straight-line movement when the target
lies directly above, below, left or right of the start point.
"""

import math

from grid import is_street_coord, manhattan


def _path_length(start, points):
    """Return the total Manhattan length of a polyline starting at ``start``."""
    total = 0
    previous = start
    for point in points:
        total += manhattan(previous, point)
        previous = point
    return total


class Route:
    """A planned path from a start point through a list of waypoints."""

    def __init__(self, start, waypoints, speed=1, straight=False):
        """Create a route.

        Args:
            start: ``(x, y)`` starting point (not included in waypoints).
            waypoints: Ordered list of ``(x, y)`` points to visit.
            speed: Movement speed in units per tick, used for time estimates.
            straight: True when the route is a direct straight-line move.
        """
        self.start = (int(start[0]), int(start[1]))
        self.waypoints = [(int(x), int(y)) for x, y in waypoints]
        self.speed = max(int(speed), 1)
        self.straight = bool(straight)
        self.distance = _path_length(self.start, self.waypoints)
        self.estimated_time = (
            math.ceil(self.distance / self.speed) if self.distance else 0
        )

    @property
    def end(self):
        """Return the final point of the route (start if no waypoints)."""
        return self.waypoints[-1] if self.waypoints else self.start

    @property
    def points(self):
        """Return the start point followed by all waypoints."""
        return [self.start] + self.waypoints


class PathPlanner:
    """Computes grid-based routes for riders."""

    prefer_streets = True

    def plan(self, start, end, speed=1):
        """Plan a route from ``start`` to ``end``.

        Special cases:
            * Same point: empty route.
            * Directly above/below/left/right: straight-line movement.
            * Otherwise: a single right-angle turn, taken on a street when
              one of the start coordinates lies on a grid line.

        Args:
            start: ``(x, y)`` starting point.
            end: ``(x, y)`` destination.
            speed: Speed in units per tick.

        Returns:
            A ``Route`` instance.
        """
        sx, sy = start
        ex, ey = end
        if (sx, sy) == (ex, ey):
            return Route(start, [], speed, straight=True)
        if sx == ex or sy == ey:
            return Route(start, [(ex, ey)], speed, straight=True)
        if self.prefer_streets and is_street_coord(sy):
            waypoints = [(ex, sy), (ex, ey)]
        elif self.prefer_streets and is_street_coord(sx):
            waypoints = [(sx, ey), (ex, ey)]
        else:
            waypoints = [(ex, sy), (ex, ey)]
        return Route(start, waypoints, speed, straight=False)

    def plan_sequence(self, start, stops, speed=1):
        """Plan a continuous route visiting several stops in order.

        Used for multi-destination path optimisation, e.g. restaurant then
        customer.

        Args:
            start: ``(x, y)`` starting point.
            stops: Iterable of ``(x, y)`` destinations, visited in order.
            speed: Speed in units per tick.

        Returns:
            A ``Route`` covering all legs.
        """
        points = []
        current = start
        for stop in stops:
            leg = self.plan(current, stop, speed)
            points.extend(leg.waypoints)
            current = leg.end
        return Route(start, points, speed, straight=False)
