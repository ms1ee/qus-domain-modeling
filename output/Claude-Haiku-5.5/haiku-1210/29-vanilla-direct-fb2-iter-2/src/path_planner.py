"""Grid-based path planning for riders.

The city is an 8x8 grid of 100x100 unit cells. Streets are the grid lines
(coordinates that are multiples of 100). Routes prefer streets: a route is
built from at most one right-angle corner, and the corner is chosen so that
as many of the two legs as possible lie on a street. When neither corner is
better, the route leaves vertically first.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

STREET_SPACING = 100


class PathPlanner:
    """Stateless helper that produces axis-aligned waypoint lists."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is a multiple of the grid spacing.
        """
        return x % STREET_SPACING == 0 or y % STREET_SPACING == 0

    @staticmethod
    def plan(start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal`` (start excluded).

        Cases handled:
        - Already at goal: empty list.
        - Directly above/below or left/right of goal: straight move.
        - Otherwise: one right-angle corner, preferring streets. Ties use the
          corner reached by moving vertically first.

        Args:
            start: Current (x, y) position.
            goal: Target (x, y) position.

        Returns:
            Ordered list of waypoints ending at ``goal``; empty if already there.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            # Special case: directly above/below or beside the target.
            return [(gx, gy)]
        # Corner A: horizontal leg on y=sy, then vertical leg on x=gx.
        score_a = int(sy % STREET_SPACING == 0) + int(gx % STREET_SPACING == 0)
        # Corner B: vertical leg on x=sx, then horizontal leg on y=gy.
        score_b = int(sx % STREET_SPACING == 0) + int(gy % STREET_SPACING == 0)
        corner = (sx, gy) if score_b >= score_a else (gx, sy)
        return [corner, (gx, gy)]

    @staticmethod
    def plan_route(start: Sequence[int], stops: Sequence[Sequence[int]]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting (x, y) position.
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Full point list beginning with ``start`` and passing every stop.
        """
        points: List[Point] = [(int(start[0]), int(start[1]))]
        current = points[0]
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            points.extend(PathPlanner.plan(current, target))
            current = target
        return points

    @staticmethod
    def route_length(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of an axis-aligned route.

        Args:
            points: Route points including the starting point.

        Returns:
            Sum of segment lengths in units.
        """
        total = 0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            total += abs(bx - ax) + abs(by - ay)
        return total
