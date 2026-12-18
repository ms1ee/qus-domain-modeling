"""Grid-based path planning on the 8x8 street network.

Streets are the grid lines where x or y is a multiple of COORD_STEP.
Locations (restaurants, customers, rider stops) are street intersections.
Every planned leg is an axis-aligned sequence of at most two segments
(a right-angle turn), so riders always travel along streets.
"""

from typing import Iterable, List, Optional, Sequence, Set, Tuple

from config import COORD_STEP, MAP_SIZE

Point = Tuple[int, int]


def snap_to_lattice(value: int) -> int:
    """Clamp a raw coordinate to [0, MAP_SIZE] and snap it to the nearest street line.

    Args:
        value: Raw integer coordinate.

    Returns:
        A multiple of COORD_STEP within the map bounds.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    snapped = int(round(clamped / COORD_STEP)) * COORD_STEP
    return max(0, min(MAP_SIZE, snapped))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_on_street(point: Point) -> bool:
    """Return True if ``point`` lies on a street within the map bounds.

    Args:
        point: Point to test.

    Returns:
        True when the point is inside the map and on a grid line.
    """
    x, y = point
    inside = 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
    return inside and (x % COORD_STEP == 0 or y % COORD_STEP == 0)


class PathPlanner:
    """Computes street-following routes and advances riders along them."""

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True when start and goal share a row or column.

        This covers the special case where the target is directly above,
        below, left or right of the current position.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            True if the leg is a single straight segment (or empty).
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start: Point, goal: Point,
             occupied: Optional[Iterable[Point]] = None) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        The route is a list of waypoints excluding ``start`` and ending at
        ``goal``. An empty list means the rider is already at the goal.
        Between the two L-shaped options, the planner prefers the one whose
        corner is not occupied by another rider, which reduces path conflicts
        and the chance of two riders blocking each other.

        Args:
            start: Starting intersection.
            goal: Destination intersection.
            occupied: Positions currently occupied by other riders.

        Returns:
            Ordered list of waypoints ending at ``goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if self.is_straight(start, goal):
            return [goal]

        horizontal_first = [(goal[0], start[1]), goal]
        vertical_first = [(start[0], goal[1]), goal]
        blocked = set(occupied or ())
        if horizontal_first[0] in blocked and vertical_first[0] not in blocked:
            return vertical_first
        return horizontal_first

    def full_route(self, start: Point, stops: Sequence[Point],
                   occupied: Optional[Iterable[Point]] = None) -> List[Point]:
        """Build the continuous route visiting ``stops`` in order.

        Args:
            start: Starting position.
            stops: Destinations visited in sequence (e.g. restaurant, customer).
            occupied: Positions occupied by other riders.

        Returns:
            Route points beginning with ``start``.
        """
        occupied_set: Set[Point] = set(occupied or ())
        points: List[Point] = [(int(start[0]), int(start[1]))]
        for stop in stops:
            for waypoint in self.plan(points[-1], stop, occupied_set):
                points.append(waypoint)
        return points

    def advance(self, position: Point, waypoints: Sequence[Point],
                budget: int) -> Tuple[Point, List[Point]]:
        """Move a point along waypoints by at most ``budget`` Manhattan units.

        Args:
            position: Current position.
            waypoints: Remaining waypoints (axis-aligned legs).
            budget: Maximum distance to travel this tick.

        Returns:
            Tuple of (new position, remaining waypoints).
        """
        x, y = int(position[0]), int(position[1])
        remaining = list(waypoints)
        budget = int(budget)
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dx, dy = tx - x, ty - y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                x, y = tx, ty
                budget -= dist
                remaining.pop(0)
                continue
            # Partial move towards the waypoint; consumes the whole budget.
            if dx:
                step = min(budget, abs(dx))
                x += step if dx > 0 else -step
                budget -= step
            if budget and dy:
                step = min(budget, abs(dy))
                y += step if dy > 0 else -step
                budget -= step
            break
        return (x, y), remaining
