"""Grid-based path planning for riders on the street grid.

Streets are the grid lines where x or y is a multiple of CELL_SIZE. Riders
travel along streets using right-angle (L-shaped) routes: one straight leg,
a corner at an intersection, then a second straight leg. The planner prefers
the corner whose legs lie on streets, which keeps movement on roads.
"""

import config


def _on_street(value):
    """Return True if a coordinate lies on a street grid line."""
    return value % config.CELL_SIZE == 0


def _advance(current, target, budget):
    """Move ``current`` toward ``target`` by at most ``budget`` units."""
    delta = target - current
    if delta == 0 or budget <= 0:
        return current
    step = min(abs(delta), budget)
    return current + step if delta > 0 else current - step


class PathPlanner:
    """Pathfinding helper with street-priority and special-case handling."""

    @staticmethod
    def horizontal_first(x, y, gx, gy):
        """Decide whether the L-route should move horizontally first.

        Scores each candidate corner by how many of its legs lie on streets.

        Returns:
            bool: True to move horizontally first, False for vertically first.
        """
        via_horizontal = int(_on_street(y)) + int(_on_street(gx))
        via_vertical = int(_on_street(gy)) + int(_on_street(x))
        return via_horizontal >= via_vertical

    @classmethod
    def next_position(cls, x, y, goal, speed):
        """Compute the position after one tick of movement.

        Special cases:
            * Rider directly above/below the target (same x): move vertically only.
            * Rider directly beside the target (same y): move horizontally only.

        Args:
            x, y: Current position.
            goal: (gx, gy) target position.
            speed: Maximum units to move this tick.

        Returns:
            tuple[int, int, bool]: New (x, y) and whether the special
            "directly above/below" case was applied.
        """
        gx, gy = goal
        if (x, y) == (gx, gy):
            return x, y, False
        if x == gx:
            return x, _advance(y, gy, speed), True
        if y == gy:
            return _advance(x, gx, speed), y, False
        if cls.horizontal_first(x, y, gx, gy):
            nx = _advance(x, gx, speed)
            ny = _advance(y, gy, speed - abs(nx - x))
        else:
            ny = _advance(y, gy, speed)
            nx = _advance(x, gx, speed - abs(ny - y))
        return nx, ny, False

    @classmethod
    def plan_route(cls, start, goal):
        """Plan a street-following route from ``start`` to ``goal``.

        Returns:
            list[tuple[int, int]]: Waypoints including start and goal.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return [(sx, sy)]
        if sx == gx or sy == gy:
            return [(sx, sy), (gx, gy)]
        if cls.horizontal_first(sx, sy, gx, gy):
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        return [(sx, sy), corner, (gx, gy)]

    @classmethod
    def plan_order_route(cls, rider_pos, restaurant, customer):
        """Plan the continuous route rider -> restaurant -> customer.

        Returns:
            list[tuple[int, int]]: Combined waypoints without duplicates.
        """
        leg1 = cls.plan_route(rider_pos, restaurant)
        leg2 = cls.plan_route(restaurant, customer)
        return leg1 + leg2[1:]

    @staticmethod
    def path_length(points):
        """Return the total Manhattan length of a waypoint list."""
        total = 0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            total += abs(ax - bx) + abs(ay - by)
        return total
