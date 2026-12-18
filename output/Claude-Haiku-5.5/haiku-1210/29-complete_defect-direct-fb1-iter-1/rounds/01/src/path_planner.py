"""Grid-based path planning along streets.

Riders can only travel along streets, i.e. along lines whose x or y
coordinate is a multiple of 100. Every planned route is a list of
axis-aligned corner points, so each leg is a straight street segment.
"""

import grid


class PathPlanner:
    """Plans street-constrained routes on the 8x8 grid.

    Special cases handled:
        * Target directly above/below/left/right of the start: a straight
          single-leg route is produced.
        * Multi-destination routes: legs are chained so the rider moves
          continuously from the restaurant to the customer.
        * Conflict avoidance: when ``occupied`` points are supplied, the
          corner producing fewer occupied points on its legs is chosen.
    """

    @staticmethod
    def is_on_street(point):
        """Return True if ``point`` lies on a street grid line."""
        x, y = point
        return x % grid.CELL_SIZE == 0 or y % grid.CELL_SIZE == 0

    @staticmethod
    def snap_to_intersection(point):
        """Snap a point to the nearest street intersection."""
        return (grid.snap_to_street_line(point[0]),
                grid.snap_to_street_line(point[1]))

    @staticmethod
    def _on_segment(point, a, b):
        """Return True if ``point`` lies on the axis-aligned segment a-b."""
        if a[0] == b[0] == point[0]:
            return min(a[1], b[1]) <= point[1] <= max(a[1], b[1])
        if a[1] == b[1] == point[1]:
            return min(a[0], b[0]) <= point[0] <= max(a[0], b[0])
        return False

    def _count_occupied(self, a, b, c, occupied):
        """Count occupied points on the legs a-b and b-c (excluding ends)."""
        count = 0
        for point in occupied:
            if point in (a, c):
                continue
            if self._on_segment(point, a, b) or self._on_segment(point, b, c):
                count += 1
        return count

    def plan(self, start, goal, occupied=None):
        """Plan an axis-aligned street route from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` starting point (snapped to an intersection).
            goal: ``(x, y)`` destination point (snapped to an intersection).
            occupied: Optional iterable of points to avoid when choosing
                between the two possible corners.

        Returns:
            A list of waypoints (corner points followed by the goal). The
            list is empty when the start and goal coincide.
        """
        start = self.snap_to_intersection(start)
        goal = self.snap_to_intersection(goal)
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            # Directly above/below or left/right: straight single leg.
            return [goal]

        horizontal_first = (goal[0], start[1])
        vertical_first = (start[0], goal[1])
        corner = horizontal_first
        if occupied:
            occupied_set = set(occupied)
            cost_h = self._count_occupied(
                start, horizontal_first, goal, occupied_set)
            cost_v = self._count_occupied(
                start, vertical_first, goal, occupied_set)
            if cost_v < cost_h:
                corner = vertical_first
        return [corner, goal]

    def plan_multi(self, start, stops):
        """Plan one continuous route through several stops in order.

        Args:
            start: Starting ``(x, y)`` point.
            stops: Ordered iterable of ``(x, y)`` destinations.

        Returns:
            Concatenated waypoint list covering every stop.
        """
        points = []
        current = self.snap_to_intersection(start)
        for stop in stops:
            leg = self.plan(current, stop)
            points.extend(leg)
            current = self.snap_to_intersection(stop)
        return points

    def route_length(self, start, waypoints):
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in waypoints:
            total += grid.manhattan(current, point)
            current = point
        return total
