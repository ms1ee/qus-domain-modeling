"""Grid-based path planning for riders on the 800x800 (8x8 cell) map.

Streets are the grid lines located at multiples of 100 on either axis.
Movement is strictly horizontal or vertical (right-angle turns only), and the
planner prefers the L-shaped route whose straight segments lie on streets.
"""

import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100

Point = Tuple[int, int]


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Computes grid-constrained movement steps for riders."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True when the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    def route_score(self, x: int, y: int, tx: int, ty: int,
                    horizontal_first: bool) -> int:
        """Score an L-shaped route by how many of its segments follow streets.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            horizontal_first: Route orientation to score.

        Returns:
            Number of street-aligned segments (0, 1 or 2).
        """
        if horizontal_first:
            return int(y % CELL_SIZE == 0) + int(tx % CELL_SIZE == 0)
        return int(x % CELL_SIZE == 0) + int(ty % CELL_SIZE == 0)

    def prefers_horizontal(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the horizontal-first route is preferred."""
        return (self.route_score(x, y, tx, ty, True)
                >= self.route_score(x, y, tx, ty, False))

    def plan_route(self, start: Point, goal: Point) -> List[Point]:
        """Return the preferred right-angle route as a list of waypoints.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            Waypoints from ``start`` to ``goal`` (corner included if needed).
        """
        sx, sy = start
        gx, gy = goal
        if self.prefers_horizontal(sx, sy, gx, gy):
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        points: List[Point] = [start]
        if corner != start and corner != goal:
            points.append(corner)
        if goal != points[-1]:
            points.append(goal)
        return points

    @staticmethod
    def _advance(current: int, target: int, speed: int) -> int:
        """Move a single coordinate toward ``target`` by at most ``speed``."""
        distance = abs(target - current)
        return current + _sign(target - current) * min(speed, distance)

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Point:
        """Compute the position reached after one tick of movement.

        Special cases:
            * Target directly above or below (same x): move vertically only.
            * Target directly left or right (same y): move horizontally only.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum units to travel this tick.

        Returns:
            The new ``(x, y)`` position (never beyond the target).
        """
        if speed <= 0 or (x, y) == (tx, ty):
            return x, y
        if x == tx:
            return x, self._advance(y, ty, speed)
        if y == ty:
            return self._advance(x, tx, speed), y

        horizontal_first = self.prefers_horizontal(x, y, tx, ty)
        budget = speed
        while budget > 0 and (x, y) != (tx, ty):
            if horizontal_first:
                if x != tx:
                    step = min(budget, abs(tx - x))
                    x += _sign(tx - x) * step
                else:
                    step = min(budget, abs(ty - y))
                    y += _sign(ty - y) * step
            else:
                if y != ty:
                    step = min(budget, abs(ty - y))
                    y += _sign(ty - y) * step
                else:
                    step = min(budget, abs(tx - x))
                    x += _sign(tx - x) * step
            budget -= step
        return x, y
