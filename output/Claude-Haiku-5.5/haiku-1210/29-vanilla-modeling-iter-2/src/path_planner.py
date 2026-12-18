"""Grid-based path planning for riders.

Routes are Manhattan (axis-aligned) polylines. The planner prefers routes
whose legs run along streets (grid lines) and treats targets located
directly above/below (or left/right of) the rider as special straight-line
cases. Riders never block each other, so no path conflict can produce a
deadlock: co-location is allowed and every rider always progresses.
"""

import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

from grid_map import CELL_SIZE

Point = Tuple[int, int]


@dataclass
class Path:
    """A planned route.

    Attributes:
        waypoints: Ordered points to visit after the start point.
        total_distance: Total Manhattan length of the route.
        estimated_ticks: Ticks required at the planner speed.
        straight: True when the route is a single straight line
            (special case: target directly above/below or beside).
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0
    straight: bool = False


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Computes street-preferring grid routes."""

    def __init__(self, speed: int = 10, prefer_streets: bool = True) -> None:
        """Create a planner.

        Args:
            speed: Rider speed in units per tick (used for tick estimates).
            prefer_streets: Whether corners on street lines are preferred.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        self.speed = int(speed)
        self.prefer_streets = prefer_streets

    def _choose_corner(self, start: Point, goal: Point) -> Point:
        """Select the right-angle corner for an L-shaped route.

        Option A travels horizontally along ``y = start_y`` then vertically
        along ``x = goal_x``. Option B travels vertically first. The option
        whose legs lie on more streets is preferred; ties choose option A.

        Args:
            start: Starting point.
            goal: Target point.

        Returns:
            The corner point.
        """
        sx, sy = start
        gx, gy = goal
        corner_a = (gx, sy)
        corner_b = (sx, gy)
        if not self.prefer_streets:
            return corner_a
        score_a = int(sy % CELL_SIZE == 0) + int(gx % CELL_SIZE == 0)
        score_b = int(sx % CELL_SIZE == 0) + int(gy % CELL_SIZE == 0)
        return corner_b if score_b > score_a else corner_a

    def plan(self, start: Point, goal: Point) -> Path:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            A Path whose waypoints exclude the start point.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return Path([], 0.0, 0, True)

        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            waypoints = [goal]
            straight = True
        else:
            corner = self._choose_corner(start, goal)
            waypoints = [corner, goal]
            straight = False

        total = 0
        previous = start
        for point in waypoints:
            total += manhattan(previous, point)
            previous = point
        ticks = math.ceil(total / self.speed)
        return Path(waypoints, float(total), ticks, straight)

    def plan_multi(self, start: Point, stops: Sequence[Point]) -> Path:
        """Plan a continuous route visiting several stops in order.

        Used for the restaurant-then-customer route of an order.

        Args:
            start: Current position.
            stops: Ordered destinations.

        Returns:
            A Path covering all legs.
        """
        current = (int(start[0]), int(start[1]))
        waypoints: List[Point] = []
        total = 0.0
        for stop in stops:
            leg = self.plan(current, stop)
            waypoints.extend(leg.waypoints)
            total += leg.total_distance
            current = (int(stop[0]), int(stop[1]))
        ticks = math.ceil(total / self.speed) if total else 0
        return Path(waypoints, total, ticks, False)
