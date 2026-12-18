"""Grid-based path planning for riders on the 8x8 street map.

Streets are the grid lines of the 800x800 map (points whose x or y coordinate
is a multiple of 100). Restaurant and customer locations are cell centers
(coordinates ending in 50). Routes are sequences of axis-aligned waypoints.

Planning rules:
1. Already at the goal: empty route.
2. Goal in the same row or column: straight move (special case).
3. Otherwise: move horizontally to the goal's column, then vertically to the
   goal (a single right-angle turn).
"""


class PathPlanner:
    """Computes axis-aligned routes made of right-angle segments.

    Attributes:
        route (list[tuple[int, int]]): Waypoints of the most recent plan.
    """

    def __init__(self):
        """Create a planner with an empty route."""
        self.route = []

    @staticmethod
    def is_street(x, y):
        """Return True if the point (x, y) lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % 100 == 0 or y % 100 == 0

    @staticmethod
    def is_special_case(start, goal):
        """Return True when start and goal share a row or column.

        This covers the case where the rider is directly above or below (or
        left/right of) the target, which is handled by a straight movement.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start, goal):
        """Plan waypoints from ``start`` to ``goal``.

        The returned list excludes ``start`` and ends with ``goal``. An empty
        list is returned when the rider is already at the goal.

        Args:
            start: (x, y) current position.
            goal: (x, y) target position.

        Returns:
            list[tuple[int, int]]: Ordered waypoints.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            self.route = []
            return []

        if self.is_special_case(start, goal):
            waypoints = [goal]
        else:
            waypoints = [(goal[0], start[1]), goal]

        self.route = list(waypoints)
        return list(waypoints)

    def plan_sequence(self, start, stops):
        """Plan a continuous path through several destinations in order.

        Used for the multi-destination route restaurant -> customer.

        Args:
            start: (x, y) starting position.
            stops: Iterable of (x, y) destinations visited in order.

        Returns:
            list[tuple[int, int]]: Concatenated waypoints.
        """
        waypoints = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            waypoints.extend(self.plan(current, stop))
            current = (int(stop[0]), int(stop[1]))
        self.route = list(waypoints)
        return list(waypoints)

    @staticmethod
    def route_length(start, waypoints):
        """Return the total Manhattan length of the waypoint chain.

        Args:
            start: (x, y) starting point.
            waypoints: Ordered axis-aligned waypoints.

        Returns:
            int: Total travelled distance in map units.
        """
        total = 0
        cur_x, cur_y = start
        for wx, wy in waypoints:
            total += abs(wx - cur_x) + abs(wy - cur_y)
            cur_x, cur_y = wx, wy
        return total
