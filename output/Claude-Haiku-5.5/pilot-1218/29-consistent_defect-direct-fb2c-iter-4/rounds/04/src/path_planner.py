"""Grid-based path planning for riders moving along city streets.

The city is an 800x800 unit map divided into 100x100 blocks. Streets run
along lines whose x or y coordinate is a multiple of 100; restaurants and
customers sit at street intersections (multiples of 100 on both axes).

Movement is street-first: a rider that is off the street grid (for example
the initial position (435, 385)) first moves vertically to the nearest
horizontal street. It then moves horizontally toward the target and finally
vertically, so the rider stays on a street at every tick.

Deadlock and conflict handling: riders never block each other and every
tick either reduces the remaining distance or leaves the rider waiting for
a new order, so the simulation always makes progress and cannot deadlock.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[int, int]

GRID_UNIT = 100
MAP_MAX = 800


class PathPlanner:
    """Stateless helper providing movement steps and route construction."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line."""
        return x % GRID_UNIT == 0 or y % GRID_UNIT == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return x % GRID_UNIT == 0 and y % GRID_UNIT == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def step(x: int, y: int, target_x: int, target_y: int,
             speed: int) -> Tuple[int, int, bool]:
        """Advance a position by up to ``speed`` units toward a target.

        If the rider is off the street grid, it first moves vertically to the
        nearest horizontal street. Then horizontal movement is performed,
        followed by vertical movement with any remaining budget. When the
        rider is directly above or below the target (same x) the movement is
        purely vertical (special case).

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            speed: Maximum distance to travel this tick (units).

        Returns:
            Tuple ``(new_x, new_y, special_case)`` where ``special_case`` is
            True when the new position is directly above or below the target.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        remaining = speed

        if not PathPlanner.is_street(x, y):
            line = ((y + GRID_UNIT // 2) // GRID_UNIT) * GRID_UNIT
            delta = line - y
            move = min(abs(delta), remaining)
            y += move if delta > 0 else -move
            remaining -= move

        dx = target_x - x
        if dx != 0 and remaining > 0:
            move = min(abs(dx), remaining)
            x += move if dx > 0 else -move
            remaining -= move

        dy = target_y - y
        if dy != 0 and remaining > 0:
            move = min(abs(dy), remaining)
            y += move if dy > 0 else -move

        special = x == target_x and y != target_y
        return x, y, special

    @staticmethod
    def plan_route(points: Sequence[Point]) -> List[Point]:
        """Build a street-following route through a sequence of points.

        Each leg is expressed as a horizontal segment followed by a vertical
        segment, producing right-angle turns only.

        Args:
            points: Ordered waypoints, the first being the start position.

        Returns:
            List of corner points, including start and end points.

        Raises:
            ValueError: If no points are given.
        """
        if not points:
            raise ValueError("at least one point is required")
        route: List[Point] = [(int(points[0][0]), int(points[0][1]))]
        for tx, ty in points[1:]:
            tx, ty = int(tx), int(ty)
            cx, cy = route[-1]
            if cx != tx and cy != ty:
                route.append((tx, cy))
            if route[-1] != (tx, ty):
                route.append((tx, ty))
        return route

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route."""
        total = 0
        for a, b in zip(route, route[1:]):
            total += PathPlanner.manhattan(a, b)
        return total

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Return the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick (must be positive).

        Returns:
            Ceiling of ``distance / speed``.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(distance / speed))
