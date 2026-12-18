"""Grid-based path planning along the street network.

Streets are the grid lines of the map: every coordinate that is a multiple of
CELL_SIZE (100) lies on a street. Riders always travel along streets, turning
only at intersections, and prefer horizontal-first movement when a turn is
required.
"""

import logging

from constants import CELL_SIZE

logger = logging.getLogger(__name__)


class PathPlanner:
    """Stateless helper providing movement steps and route computation."""

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: (x, y) tuple.
            b: (x, y) tuple.

        Returns:
            Integer Manhattan distance |ax-bx| + |ay-by|.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_on_street(pos):
        """Return True if ``pos`` lies on a street (grid line).

        Args:
            pos: (x, y) tuple.
        """
        x, y = pos
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(pos):
        """Return True if ``pos`` is a street intersection.

        Args:
            pos: (x, y) tuple.
        """
        return pos[0] % CELL_SIZE == 0 and pos[1] % CELL_SIZE == 0

    @staticmethod
    def is_straight_line(start, goal):
        """Return True if start and goal share an x or y coordinate.

        This is the special case where the target is directly above/below
        (or directly left/right of) the rider and movement is one-axis only.

        Args:
            start: (x, y) tuple.
            goal: (x, y) tuple.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def _step_toward(value, target, step):
        """Return the signed displacement moving ``value`` toward ``target``.

        The displacement never overshoots the target.

        Args:
            value: Current coordinate.
            target: Target coordinate.
            step: Maximum magnitude of the displacement.
        """
        delta = target - value
        if delta == 0:
            return 0
        direction = 1 if delta > 0 else -1
        return direction * min(step, abs(delta))

    @staticmethod
    def _grid_line_ahead(value, target):
        """Return the nearest grid line between ``value`` and ``target``.

        Args:
            value: Current non-grid coordinate.
            target: Coordinate that determines the search direction.
        """
        if target > value:
            return -(-value // CELL_SIZE) * CELL_SIZE  # ceil to grid line
        return (value // CELL_SIZE) * CELL_SIZE  # floor to grid line

    @classmethod
    def next_step(cls, current, target, speed):
        """Compute the rider's position after one tick of movement.

        Movement rules:
            * Same x as target: straight vertical movement (special case).
            * Same y as target: straight horizontal movement (special case).
            * Otherwise travel horizontally along the current street first,
              then vertically along the target's column (right-angle turn).
            * If the rider is off an intersection, it first moves to the next
              grid line toward the target so it can turn safely.

        Args:
            current: Rider's (x, y) position.
            target: Destination (x, y) position.
            speed: Maximum distance covered in one tick (units).

        Returns:
            The new (x, y) position after one tick.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("Speed must be positive.")
        x, y = current
        tx, ty = target
        if current == target:
            return current
        if x == tx:
            return (x, y + cls._step_toward(y, ty, speed))
        if y == ty:
            return (x + cls._step_toward(x, tx, speed), y)
        if y % CELL_SIZE == 0:
            return (x + cls._step_toward(x, tx, speed), y)
        grid_y = cls._grid_line_ahead(y, ty)
        return (x, y + cls._step_toward(y, grid_y, speed))

    @classmethod
    def plan_route(cls, start, goal, blocked=None):
        """Plan a street-following route between two points.

        Straight routes are returned directly. Otherwise an L-shaped route with
        one right-angle corner is produced. The horizontal-first corner is
        preferred; the vertical-first corner is used when the preferred corner
        is blocked (conflict avoidance).

        Args:
            start: Starting (x, y) point.
            goal: Destination (x, y) point.
            blocked: Optional set of corner points to avoid.

        Returns:
            List of waypoints starting with ``start`` and ending with ``goal``.
        """
        if start == goal:
            return [start]
        if cls.is_straight_line(start, goal):
            return [start, goal]
        blocked = blocked or set()
        corner_h = (goal[0], start[1])
        corner_v = (start[0], goal[1])
        if corner_h not in blocked or corner_v in blocked:
            return [start, corner_h, goal]
        return [start, corner_v, goal]

    @classmethod
    def plan_multi_route(cls, start, stops, blocked=None):
        """Plan one continuous route visiting several stops in order.

        Args:
            start: Starting (x, y) point.
            stops: Ordered iterable of (x, y) destinations.
            blocked: Optional set of corner points to avoid.

        Returns:
            Combined waypoint list without duplicated joints.
        """
        route = [start]
        current = start
        for stop in stops:
            segment = cls.plan_route(current, stop, blocked)
            route.extend(segment[1:])
            current = stop
        return route

    @classmethod
    def route_length(cls, route):
        """Return the total Manhattan length of a waypoint route.

        Args:
            route: List of (x, y) waypoints.
        """
        return sum(cls.manhattan(a, b) for a, b in zip(route, route[1:]))
