"""Grid-based path planning for riders.

Riders move only with axis-aligned steps (horizontal or vertical), so the
route length is always the Manhattan distance between the endpoints, which is
the minimum possible for such movement. Planning rules:

* Start and goal on the same vertical or horizontal line: direct straight
  movement (special case, "directly above/below" or "beside").
* Otherwise: two L-shaped candidate routes exist (through the corner
  ``(goal.x, start.y)`` or ``(start.x, goal.y)``). The planner prefers the
  corner whose legs run along a street line (x or y a multiple of 100). If the
  preferred corner is occupied by another rider, the other corner is used.
"""

import logging
from typing import Iterable, List, Optional, Sequence, Set

from order_model import CELL_SIZE, MAP_SIZE, Point, manhattan

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plan axis-aligned routes on the street grid.

    Attributes:
        map_size: Size of the square map in units.
        street_spacing: Distance between neighbouring street lines.
    """

    def __init__(self, map_size: int = MAP_SIZE, street_spacing: int = CELL_SIZE) -> None:
        """Create a planner.

        Args:
            map_size: Size of the map in units (default 800).
            street_spacing: Spacing between streets (default 100).
        """
        self.map_size = map_size
        self.street_spacing = street_spacing

    def snap_to_street(self, point: Sequence[int]) -> Point:
        """Return the nearest street intersection to ``point``.

        Args:
            point: ``(x, y)`` coordinates.

        Returns:
            Intersection coordinates, clamped to the map.
        """
        return (self._snap_axis(int(point[0])), self._snap_axis(int(point[1])))

    def _snap_axis(self, value: int) -> int:
        half = self.street_spacing // 2
        snapped = ((value + half) // self.street_spacing) * self.street_spacing
        return min(max(snapped, 0), self.map_size)

    def _on_street(self, value: int) -> bool:
        """Return True if a coordinate lies on a street line."""
        return value % self.street_spacing == 0

    def _street_score(self, start: Point, corner: Point, goal: Point) -> int:
        """Count how many legs of the route run along a street line."""
        score = 0
        if start[1] == corner[1] and self._on_street(start[1]):
            score += 1
        if corner[0] == goal[0] and self._on_street(goal[0]):
            score += 1
        return score

    def plan(
        self,
        start: Sequence[int],
        goal: Sequence[int],
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.
            occupied: Intersections currently occupied by other riders.

        Returns:
            Ordered list of waypoints, excluding ``start`` and ending with
            ``goal``. Empty if the rider is already at the goal.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        if start_pt == goal_pt:
            return []

        # Special case: goal directly above/below or beside the rider.
        if start_pt[0] == goal_pt[0] or start_pt[1] == goal_pt[1]:
            return [goal_pt]

        blocked: Set[Point] = set(occupied) if occupied else set()
        corner_a = (goal_pt[0], start_pt[1])  # horizontal first
        corner_b = (start_pt[0], goal_pt[1])  # vertical first

        score_a = self._street_score(start_pt, corner_a, goal_pt)
        score_b = self._street_score(start_pt, corner_b, goal_pt)
        if score_b > score_a:
            first, second = corner_b, corner_a
        else:
            first, second = corner_a, corner_b

        corner = first
        if corner in blocked and second not in blocked:
            corner = second

        waypoints = self._compact(start_pt, [corner, goal_pt])
        logger.debug("planned route %s -> %s: %s", start_pt, goal_pt, waypoints)
        return waypoints

    @staticmethod
    def _compact(start: Point, points: Iterable[Point]) -> List[Point]:
        """Remove consecutive duplicate waypoints."""
        result: List[Point] = []
        previous = start
        for point in points:
            if point != previous:
                result.append(point)
                previous = point
        return result

    @staticmethod
    def route_length(start: Sequence[int], waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            start: Starting position.
            waypoints: Ordered waypoints.

        Returns:
            Sum of the Manhattan distances between consecutive points.
        """
        total = 0
        previous = (int(start[0]), int(start[1]))
        for point in waypoints:
            total += manhattan(previous, point)
            previous = point
        return total
