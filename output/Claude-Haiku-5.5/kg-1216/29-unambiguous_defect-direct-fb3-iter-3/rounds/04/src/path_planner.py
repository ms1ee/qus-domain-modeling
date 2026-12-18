"""Grid-based path planning for riders.

Routes always follow streets where possible. A route is a list of waypoints;
every consecutive pair of points (including the rider's current position)
shares an x or y coordinate, so each leg is a horizontal or vertical segment.
"""

from __future__ import annotations

from typing import Iterable, Optional

from grid import CELL_SIZE, manhattan

Point = tuple[int, int]


def _off_street(fixed_coord: int) -> int:
    """Return 0 if a straight segment at this fixed coordinate is on a street."""
    return 0 if fixed_coord % CELL_SIZE == 0 else 1


def route_length(start: Point, route: Iterable[Point]) -> int:
    """Return the total Manhattan length of a route starting at ``start``."""
    total = 0
    current = start
    for point in route:
        total += manhattan(current, point)
        current = point
    return total


class PathPlanner:
    """Plan right-angle routes that prefer streets and avoid crowded corners.

    Deadlock avoidance is handled by the Rider class (lower-ID moving riders
    have priority at shared waypoints). The planner reduces conflicts by
    selecting, where possible, a corner that is on a street and not occupied
    by another rider.
    """

    def plan(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Iterable[Point]] = None,
    ) -> list[Point]:
        """Compute a route from ``start`` to ``goal``.

        Special cases:
            * Same point: empty route.
            * Directly above/below/left/right of the target: a single straight
              leg to the goal.
            * Otherwise: an L-shaped route with two possible corners. The
              planner prefers the corner whose segments lie on streets and
              whose corner is not occupied.

        Args:
            start: Current position.
            goal: Target position.
            occupied: Points currently occupied by other riders.

        Returns:
            Waypoints to visit in order, ending with ``goal``. Empty if
            ``start == goal``.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]

        blocked = set(occupied) if occupied else set()

        corner_h = (gx, sy)  # horizontal first, then vertical
        cost_h = (_off_street(sy) + _off_street(gx), int(corner_h in blocked), 0)

        corner_v = (sx, gy)  # vertical first, then horizontal
        cost_v = (_off_street(sx) + _off_street(gy), int(corner_v in blocked), 1)

        corner = corner_h if cost_h <= cost_v else corner_v
        return [corner, (gx, gy)]

    def plan_multi(
        self,
        start: Point,
        stops: Iterable[Point],
        occupied: Optional[Iterable[Point]] = None,
    ) -> list[Point]:
        """Plan one continuous route through several stops in order.

        This is used for the restaurant-then-customer path so that the rider
        never backtracks between legs.

        Args:
            start: Starting position.
            stops: Ordered destinations (for example restaurant, then customer).
            occupied: Points currently occupied by other riders.

        Returns:
            Concatenated waypoints for all legs.
        """
        route: list[Point] = []
        current = start
        occupied_set = set(occupied) if occupied else set()
        for stop in stops:
            leg = self.plan(current, stop, occupied_set)
            route.extend(leg)
            current = stop
        return route
