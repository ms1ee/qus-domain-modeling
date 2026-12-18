"""Grid-based path planning for riders on the 8x8 street map.

Streets are the grid lines of the 800x800 map (points whose x or y coordinate
is a multiple of 100). Restaurant and customer locations are cell centers
(coordinates ending in 50). Routes are sequences of axis-aligned waypoints.

Planning rules:
1. Already at the goal: empty route.
2. Goal in the same row or column: straight move (special case).
3. Start off the street grid: first move to the nearest street point
   (the shorter of snapping x or y to the nearest grid line).
4. From a street point: travel along the street first, then turn towards
   the goal, so that the bulk of the movement stays on streets.
"""


class PathPlanner:
    """Computes axis-aligned routes that prefer movement along streets.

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

    @staticmethod
    def _nearest_grid_value(value):
        """Return the nearest multiple of 100 to ``value``."""
        return int(round(value / 100.0)) * 100

    def _nearest_street_point(self, point):
        """Return the closest street point reachable by one axis-aligned move.

        Candidates are snapping x to the nearest grid line (horizontal move)
        or snapping y to the nearest grid line (vertical move). The candidate
        with the shorter move wins; ties prefer the vertical snap.
        """
        x, y = point
        snap_x = (self._nearest_grid_value(x), y)
        snap_y = (x, self._nearest_grid_value(y))
        dist_x = abs(snap_x[0] - x)
        dist_y = abs(snap_y[1] - y)
        if dist_y <= dist_x:
            return snap_y
        return snap_x

    @staticmethod
    def _street_route(current, goal):
        """Waypoints from a street point to the goal, staying on streets.

        Returns a list excluding ``current`` and ending with ``goal``.
        """
        if current == goal:
            return []
        if current[0] == goal[0] or current[1] == goal[1]:
            return [goal]
        if current[1] % 100 == 0:
            corner = (goal[0], current[1])  # travel along horizontal street
        else:
            corner = (current[0], goal[1])  # travel along vertical street
        waypoints = []
        if corner != current:
            waypoints.append(corner)
        waypoints.append(goal)
        return waypoints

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
            waypoints = []
            current = start
            if not self.is_street(*current):
                snap = self._nearest_street_point(current)
                if snap != current:
                    waypoints.append(snap)
                current = snap
            waypoints.extend(self._street_route(current, goal))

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
