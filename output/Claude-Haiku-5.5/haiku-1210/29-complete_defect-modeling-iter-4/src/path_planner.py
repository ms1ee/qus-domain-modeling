"""Grid-based path planning.

Routes are axis-aligned (horizontal and vertical segments with right-angle
turns). When street priority is enabled, the planner prefers the L-shaped
corner whose segments run along street lines.
"""

import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

from grid_map import GridMap, is_street_line, validate_point

Point = Tuple[int, int]


@dataclass
class Route:
    """A planned path between points.

    Attributes:
        path_points: Ordered list of points, starting with the origin.
        total_distance: Sum of Manhattan segment lengths in units.
        estimated_time: Ticks needed at the requested speed.
    """

    path_points: List[Point] = field(default_factory=list)
    total_distance: int = 0
    estimated_time: int = 0


class PathPlanner:
    """Computes right-angle routes on the street grid.

    Attributes:
        street_priority: When True, corners on street lines are preferred.
        grid: The grid map the planner operates on.
    """

    def __init__(self, street_priority: bool = True, grid: GridMap = None) -> None:
        self.street_priority = street_priority
        self.grid = grid if grid is not None else GridMap()

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            ``|ax - bx| + |ay - by|``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def _choose_corner(self, start: Point, goal: Point) -> Point:
        """Pick the L-shaped corner for a diagonal route.

        Args:
            start: Origin point.
            goal: Destination point.

        Returns:
            The corner point that the route passes through.
        """
        horizontal_first = (goal[0], start[1])
        vertical_first = (start[0], goal[1])
        if not self.street_priority:
            return horizontal_first
        score_h = int(is_street_line(start[1])) + int(is_street_line(goal[0]))
        score_v = int(is_street_line(start[0])) + int(is_street_line(goal[1]))
        return vertical_first if score_v > score_h else horizontal_first

    def plan(self, start: Sequence[int], goal: Sequence[int], speed: int = 1) -> Route:
        """Plan a route from ``start`` to ``goal``.

        Straight-line routes (same x or same y) are used directly; these
        cover the "directly above or below" special case.

        Args:
            start: Origin ``(x, y)``.
            goal: Destination ``(x, y)``.
            speed: Movement speed in units per tick (must be positive).

        Returns:
            A :class:`Route` describing the path.

        Raises:
            ValueError: If the speed is not positive or a point is invalid.
        """
        start_pt = validate_point(start)
        goal_pt = validate_point(goal)
        if speed <= 0:
            raise ValueError("speed must be positive")
        if start_pt == goal_pt:
            points = [start_pt]
        elif start_pt[0] == goal_pt[0] or start_pt[1] == goal_pt[1]:
            points = [start_pt, goal_pt]
        else:
            points = [start_pt, self._choose_corner(start_pt, goal_pt), goal_pt]
        distance = sum(self.manhattan(points[i], points[i + 1]) for i in range(len(points) - 1))
        estimated = math.ceil(distance / speed) if distance else 0
        return Route(path_points=points, total_distance=distance, estimated_time=estimated)

    def plan_multi(self, start: Sequence[int], stops: Sequence[Sequence[int]], speed: int = 1) -> Route:
        """Plan one continuous route through several destinations in order.

        Used for the rider path ``current position -> restaurant -> customer``.

        Args:
            start: Origin ``(x, y)``.
            stops: Ordered destinations.
            speed: Movement speed in units per tick.

        Returns:
            A :class:`Route` covering all stops.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        points: List[Point] = [validate_point(start)]
        for stop in stops:
            segment = self.plan(points[-1], stop, speed=1).path_points
            points.extend(segment[1:])
        distance = sum(self.manhattan(points[i], points[i + 1]) for i in range(len(points) - 1))
        estimated = math.ceil(distance / speed) if distance else 0
        return Route(path_points=points, total_distance=distance, estimated_time=estimated)
