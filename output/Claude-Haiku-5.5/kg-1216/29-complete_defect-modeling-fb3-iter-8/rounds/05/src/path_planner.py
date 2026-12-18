"""Grid-based path planning for riders.

Routes are built on the lattice of grid-cell centres. Each route is made of
axis-aligned segments that follow the street network. When two L-shaped
routes are possible, the planner prefers the one that avoids cells occupied
by other riders, which provides basic conflict avoidance.
"""

from typing import Iterable, List, Optional, Tuple

Point = Tuple[int, int]


def _dedupe(points: List[Point]) -> List[Point]:
    """Remove consecutive duplicate points from a path.

    Args:
        points: Raw list of points.

    Returns:
        A new list without consecutive duplicates.
    """
    result: List[Point] = []
    for point in points:
        if not result or result[-1] != point:
            result.append(point)
    return result


class PathPlanner:
    """Compute street-following paths between two points on the grid."""

    def __init__(self, allow_street_priority: bool = True):
        """Create a planner.

        Args:
            allow_street_priority: When True, the horizontal-first corner is
                preferred on ties. When False, the vertical-first corner is
                preferred on ties.
        """
        self.allow_street_priority = bool(allow_street_priority)

    def plan(self, start: Point, goal: Point,
             occupied: Optional[Iterable[Point]] = None) -> List[Point]:
        """Plan a right-angle path from ``start`` to ``goal``.

        Special cases:
            * Same point: returns ``[start]``.
            * Directly above/below or left/right of the target: a straight
              path is returned.
            * Otherwise, two L-shaped candidates are evaluated and the one
              with fewer occupied intermediate cells is chosen.

        Args:
            start: Starting point (x, y).
            goal: Destination point (x, y).
            occupied: Points currently occupied by other riders.

        Returns:
            List of points beginning with ``start`` and ending with ``goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return [start]

        blocked = set(occupied or ())
        sx, sy = start
        gx, gy = goal
        horizontal = _dedupe([start, (gx, sy), goal])
        vertical = _dedupe([start, (sx, gy), goal])
        options = ([horizontal, vertical] if self.allow_street_priority
                   else [vertical, horizontal])

        best = None
        best_cost = None
        for path in options:
            cost = sum(1 for point in path[1:-1] if point in blocked)
            if best is None or cost < best_cost:
                best, best_cost = path, cost
        return best
