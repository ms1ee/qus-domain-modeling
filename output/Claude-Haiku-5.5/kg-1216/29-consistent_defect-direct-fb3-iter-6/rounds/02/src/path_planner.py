"""Grid-based path planning for food delivery riders.

The map is an 800x800 unit plane divided into 100x100 unit cells. Streets are
the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``. Riders only travel
along streets using axis-aligned segments: either a straight line or a single
right-angle turn. Restaurant and customer points lie on integer hundreds and
therefore sit on street intersections.
"""

import logging
from typing import Iterable, List, Optional, Sequence, Set, Tuple

import globalvar

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

CELL_SIZE = 100
MAP_MAX = 800


class PathPlanner:
    """Plans street-constrained routes between points on the map.

    Path selection prefers routes that share the fewest waypoints with other
    riders, which reduces path conflicts. Riders never block each other, so no
    deadlock can occur: they simply share streets.
    """

    def __init__(self, cell_size: int = CELL_SIZE, map_max: int = MAP_MAX) -> None:
        """Create a planner.

        Args:
            cell_size: Width/height of one grid cell in map units.
            map_max: Largest valid coordinate on the map.
        """
        self.cell_size = cell_size
        self.map_max = map_max

    def in_bounds(self, point: Point) -> bool:
        """Return True when the point lies inside the map.

        Args:
            point: ``(x, y)`` coordinates.
        """
        x, y = point
        return 0 <= x <= self.map_max and 0 <= y <= self.map_max

    def is_street_point(self, point: Point) -> bool:
        """Return True when the point lies on a street.

        Args:
            point: ``(x, y)`` coordinates.
        """
        x, y = point
        if not self.in_bounds(point):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_street_segment(self, a: Point, b: Point) -> bool:
        """Return True when the axis-aligned segment ``a``-``b`` runs on a street.

        Args:
            a: Segment start point.
            b: Segment end point.
        """
        if not (self.in_bounds(a) and self.in_bounds(b)):
            return False
        if a == b:
            return self.is_street_point(a)
        if a[1] == b[1]:
            return a[1] % self.cell_size == 0
        if a[0] == b[0]:
            return a[0] % self.cell_size == 0
        return False

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True when start and goal share an x or y coordinate.

        This is the "directly above / below / beside" special case.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def candidate_paths(self, start: Point, goal: Point) -> List[List[Point]]:
        """Build the candidate waypoint lists from start to goal.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            A list of waypoint lists (start itself is excluded).
        """
        if start == goal:
            return [[]]
        if self.is_straight(start, goal):
            return [[goal]]
        sx, sy = start
        gx, gy = goal
        return [[(gx, sy), goal], [(sx, gy), goal]]

    def _path_is_valid(self, start: Point, path: Sequence[Point]) -> bool:
        """Check that every segment of ``start + path`` runs on a street."""
        points = [start] + list(path)
        return all(
            self.is_street_segment(points[i], points[i + 1])
            for i in range(len(points) - 1)
        )

    @staticmethod
    def _occupied_positions(rider: Optional[object]) -> Set[Point]:
        """Return the positions of all riders other than ``rider``."""
        riders = globalvar.get_value("riders") or []
        return {(r.x, r.y) for r in riders if r is not rider}

    @staticmethod
    def _count_conflicts(path: Sequence[Point], occupied: Set[Point]) -> int:
        """Count waypoints of ``path`` that are currently occupied by other riders."""
        return sum(1 for point in path if point in occupied)

    def plan(self, start: Point, goal: Point, rider: Optional[object] = None) -> List[Point]:
        """Plan a street path from ``start`` to ``goal``.

        Args:
            start: Current position (must lie on a street).
            goal: Destination (must lie on a street).
            rider: Rider requesting the path; excluded from conflict checks.

        Returns:
            Ordered waypoints ending at ``goal``. Empty when start equals goal.

        Raises:
            ValueError: If no valid street path exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not self.is_street_point(start):
            raise ValueError(f"Start point {start} is not on a street")
        if not self.is_street_point(goal):
            raise ValueError(f"Goal point {goal} is not on a street")

        valid = [
            path for path in self.candidate_paths(start, goal)
            if self._path_is_valid(start, path)
        ]
        if not valid:
            raise ValueError(f"No street path from {start} to {goal}")

        occupied = self._occupied_positions(rider)
        best = min(valid, key=lambda path: self._count_conflicts(path, occupied))
        return list(best)

    def plan_multi(
        self,
        start: Point,
        stops: Iterable[Point],
        rider: Optional[object] = None,
    ) -> List[Point]:
        """Plan a continuous route visiting several stops in order.

        Args:
            start: Starting position.
            stops: Ordered destinations, e.g. restaurant then customer.
            rider: Rider requesting the route.

        Returns:
            Concatenated waypoints for all legs.
        """
        route: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            leg = self.plan(current, stop, rider)
            route.extend(leg)
            current = (int(stop[0]), int(stop[1]))
        return route

    @staticmethod
    def route_length(start: Point, path: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in path:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
