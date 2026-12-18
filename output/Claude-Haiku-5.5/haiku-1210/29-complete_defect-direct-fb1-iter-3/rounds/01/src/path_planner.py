"""Grid-based path planning for riders.

All cell centres lie on the street network (the centre lines of the 8x8
grid), so routes are composed of axis-aligned segments that follow streets.
A route between two points is either a straight street segment (when the
points share an x or y coordinate, i.e. a "directly above/below" special
case) or a right-angle L-shaped route through one corner point.
"""


class PathPlanner:
    """Computes street-following routes between map points."""

    @staticmethod
    def plan(start, goal, occupied=None):
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.
            occupied: Optional set of positions held by other riders. The
                planner prefers the corner that is not occupied, which
                reduces congestion. Riders never block each other, so no
                deadlock can occur.

        Returns:
            List of waypoints (excluding ``start``, including ``goal``).
            Empty list if already at the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            # Special case: directly above/below or left/right of target.
            return [goal]
        occupied = occupied or set()
        horizontal_corner = (goal[0], start[1])
        vertical_corner = (start[0], goal[1])
        if horizontal_corner in occupied and vertical_corner not in occupied:
            corner = vertical_corner
        else:
            corner = horizontal_corner
        return [corner, goal]

    @staticmethod
    def optimize_stop_order(start, stops):
        """Order multiple stops greedily by nearest neighbour.

        Args:
            start: Starting position ``(x, y)``.
            stops: Iterable of destination points.

        Returns:
            List of stops in visiting order.
        """
        remaining = [tuple(stop) for stop in stops]
        ordered = []
        current = (int(start[0]), int(start[1]))
        while remaining:
            nearest = min(
                remaining,
                key=lambda p: abs(p[0] - current[0]) + abs(p[1] - current[1]),
            )
            ordered.append(nearest)
            remaining.remove(nearest)
            current = nearest
        return ordered

    @staticmethod
    def plan_route(start, stops, optimize=False):
        """Plan a continuous route through several stops in sequence.

        Args:
            start: Starting position ``(x, y)``.
            stops: Ordered list of destinations.
            optimize: If True, reorder stops with nearest-neighbour first.

        Returns:
            Concatenated list of waypoints for the whole trip.
        """
        if optimize:
            stops = PathPlanner.optimize_stop_order(start, stops)
        route = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            route.extend(PathPlanner.plan(current, stop))
            current = (int(stop[0]), int(stop[1]))
        return route
