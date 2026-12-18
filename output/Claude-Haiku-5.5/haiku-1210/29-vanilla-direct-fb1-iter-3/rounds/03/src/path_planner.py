"""Grid-based path planning and movement for riders."""

from typing import Iterable, List, Sequence, Tuple

from grid import CELL_SIZE, Point, manhattan


class PathPlanner:
    """Plans street-prioritising routes and advances riders along them.

    Routes are composed of axis-aligned segments. When a rider is directly
    above or below (or beside) its target, a straight-line route is used.
    Otherwise an L-shaped route is produced whose corner lies on a street
    whenever possible.
    """

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Return waypoints from ``start`` to ``goal``.

        The start point is excluded and the goal is the last waypoint.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            A list of waypoints (empty when start equals goal).
        """
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            # Special case: directly above/below or beside the target.
            return [goal]
        # Corner A: horizontal along y=sy, then vertical along x=gx.
        corner_a = (gx, sy)
        score_a = int(sy % CELL_SIZE == 0) + int(gx % CELL_SIZE == 0)
        # Corner B: vertical along x=sx, then horizontal along y=gy.
        corner_b = (sx, gy)
        score_b = int(sx % CELL_SIZE == 0) + int(gy % CELL_SIZE == 0)
        corner = corner_b if score_b > score_a else corner_a
        return [corner, goal]

    def plan_multi(self, start: Point, stops: Iterable[Point]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Concatenated waypoints for the whole route.
        """
        waypoints: List[Point] = []
        current = start
        for stop in stops:
            waypoints.extend(self.plan(current, stop))
            current = stop
        return waypoints

    def path_length(self, start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total

    def advance(
        self, position: Point, waypoints: Sequence[Point], budget: int
    ) -> Tuple[Point, List[Point], int]:
        """Move along the waypoints using at most ``budget`` distance units.

        Args:
            position: Current position.
            waypoints: Remaining waypoints (the first is the next target).
            budget: Maximum distance to travel this tick.

        Returns:
            A tuple ``(new_position, remaining_waypoints, distance_moved)``.
        """
        x, y = position
        remaining = list(waypoints)
        moved = 0
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dx = tx - x
            dy = ty - y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                remaining.pop(0)
                continue
            if dist <= budget:
                x, y = tx, ty
                budget -= dist
                moved += dist
                remaining.pop(0)
            else:
                if dx != 0:
                    step = min(budget, abs(dx))
                    x += step if dx > 0 else -step
                else:
                    step = min(budget, abs(dy))
                    y += step if dy > 0 else -step
                moved += step
                budget -= step
        return (x, y), remaining, moved
