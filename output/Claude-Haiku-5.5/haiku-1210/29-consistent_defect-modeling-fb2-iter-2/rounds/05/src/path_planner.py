"""Grid-based path planning for riders.

The map is an 8x8 grid of 100-unit cells.  Streets lie on every grid line
(x or y is a multiple of the cell size).  Routes are built from axis-aligned
legs joined by at most one right-angle corner, so riders always travel along
streets when the endpoints are on the grid.
"""

import logging
from typing import Iterable, List, Optional, Set, Tuple

from constants import CELL_SIZE, GRID_CELLS

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class PathPlanner:
    """Plans street-following routes on the grid map.

    Attributes:
        grid_size: Number of cells per axis.
        cell_size: Side length of one cell in map units.
    """

    def __init__(self, grid_size: int = GRID_CELLS,
                 cell_size: int = CELL_SIZE) -> None:
        self.grid_size = grid_size
        self.cell_size = cell_size

    def is_street_line(self, value: int) -> bool:
        """Return True if a coordinate value lies on a street grid line."""
        return value % self.cell_size == 0

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True if the goal is directly above/below or beside start.

        This is the special case where no corner is required.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    def plan(self, start: Point, goal: Point,
             occupied: Optional[Set[Point]] = None) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        The returned list excludes ``start`` and ends with ``goal``.
        Straight-line routes (same x or y) yield a single waypoint.
        For L-shaped routes the corner with the best street alignment is
        chosen; corners occupied by other riders are avoided when possible,
        which reduces path conflicts.

        Args:
            start: Current position.
            goal: Target position.
            occupied: Points currently used by other riders.

        Returns:
            Ordered list of waypoints (empty if already at the goal).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if self.is_straight(start, goal):
            return [goal]

        occupied = occupied or set()
        corners = [(goal[0], start[1]), (start[0], goal[1])]
        best = min(corners,
                   key=lambda c: self._corner_cost(start, c, goal, occupied))
        logger.debug("Planned route %s -> %s via %s", start, goal, best)
        return [best, goal]

    def plan_full_route(self, start: Point, restaurant: Point,
                        customer: Point,
                        occupied: Optional[Set[Point]] = None) -> List[Point]:
        """Plan a continuous route: start -> restaurant -> customer.

        Args:
            start: Rider's current position.
            restaurant: Pickup point.
            customer: Drop-off point.
            occupied: Points occupied by other riders.

        Returns:
            Concatenated list of waypoints (excluding ``start``).
        """
        first = self.plan(start, restaurant, occupied)
        last_point = restaurant if not first else first[-1]
        second = self.plan(last_point, customer, occupied)
        return first + second

    def route_length(self, start: Point, waypoints: Iterable[Point]) -> int:
        """Return the total travelled length of a waypoint route.

        Args:
            start: Starting position.
            waypoints: Waypoints in order.

        Returns:
            Sum of Manhattan lengths of the axis-aligned legs.
        """
        total = 0
        prev = start
        for point in waypoints:
            total += abs(point[0] - prev[0]) + abs(point[1] - prev[1])
            prev = point
        return total

    def _corner_cost(self, start: Point, corner: Point, goal: Point,
                     occupied: Set[Point]) -> int:
        """Score a candidate corner (lower is better)."""
        cost = 0
        if not self._leg_on_street(start, corner):
            cost += 1
        if not self._leg_on_street(corner, goal):
            cost += 1
        if corner in occupied:
            cost += 2
        return cost

    def _leg_on_street(self, a: Point, b: Point) -> bool:
        """Return True if the axis-aligned leg a->b runs along a street."""
        if a[1] == b[1]:
            return self.is_street_line(a[1])
        if a[0] == b[0]:
            return self.is_street_line(a[0])
        return False
