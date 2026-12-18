"""Grid-based path planning and movement helpers.

Riders always travel along streets: they first move horizontally along the
street through their current position, then vertically along the street
through the target. A rider that is directly above or below its target
moves in a straight line (special case). Movement is non-blocking, so
riders may share streets without deadlock.
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from grid import CELL_SIZE, GridMap, cell_of
from settings import get_param

Point = Tuple[int, int]


@dataclass
class Route:
    """Planned route between two points.

    Attributes:
        path_length: Manhattan length of the route in coordinate units.
        estimated_ticks: Ticks needed at the planned speed.
        waypoints: Ordered points from start to goal (cell-sized steps).
    """

    path_length: int
    estimated_ticks: int
    waypoints: List[Point] = field(default_factory=list)


class PathPlanner:
    """Plans and executes right-angle, street-first movement on the grid."""

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner.

        Args:
            grid_map: Map used for cell lookups; a default 8x8 map if None.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def estimate_ticks(distance: int, speed: Optional[int] = None) -> int:
        """Return the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance in coordinate units.
            speed: Units per tick; defaults to the configured rider speed.

        Returns:
            Ceiling of distance divided by speed.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed is None:
            speed = get_param("rider_speed")
        if speed <= 0:
            raise ValueError("speed must be positive")
        if distance <= 0:
            return 0
        return math.ceil(distance / speed)

    def plan(self, start: Point, goal: Point, speed: Optional[int] = None) -> Route:
        """Plan a street-first route from ``start`` to ``goal``.

        The route moves horizontally first (along the street through the
        start), then vertically (along the street through the goal).

        Args:
            start: Starting ``(x, y)``.
            goal: Target ``(x, y)``.
            speed: Speed used to estimate ticks.

        Returns:
            A :class:`Route` describing the path.
        """
        sx, sy = start
        tx, ty = goal
        waypoints: List[Point] = [(sx, sy)]

        x = sx
        while x != tx:
            step = min(CELL_SIZE, abs(tx - x))
            x = x + step if tx > x else x - step
            waypoints.append((x, sy))

        y = sy
        while y != ty:
            step = min(CELL_SIZE, abs(ty - y))
            y = y + step if ty > y else y - step
            waypoints.append((tx, y))

        length = self.manhattan(start, goal)
        return Route(length, self.estimate_ticks(length, speed), waypoints)

    def cell_of_point(self, point: Point) -> Point:
        """Return the grid indices of a point using the planner's map."""
        cell = self.grid_map.cell_at(point[0], point[1])
        return cell.grid_x, cell.grid_y

    @staticmethod
    def step_toward(x: int, y: int, tx: int, ty: int, budget: int) -> Tuple[int, int, int]:
        """Advance from ``(x, y)`` toward ``(tx, ty)`` by at most ``budget``.

        Horizontal movement is performed before vertical movement, so the
        rider always stays on a street.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            budget: Maximum distance to move this call.

        Returns:
            Tuple ``(new_x, new_y, used)`` where ``used`` is the distance moved.
        """
        if budget <= 0:
            return x, y, 0
        used = 0
        if x != tx:
            d = min(budget, abs(tx - x))
            x = x + d if tx > x else x - d
            used += d
            budget -= d
        if budget > 0 and y != ty:
            d = min(budget, abs(ty - y))
            y = y + d if ty > y else y - d
            used += d
        return x, y, used

    @staticmethod
    def is_directly_aligned(x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the rider is directly above or below the target.

        This is the special case where the rider moves in a straight
        vertical line toward the target.
        """
        return x == tx and y != ty
