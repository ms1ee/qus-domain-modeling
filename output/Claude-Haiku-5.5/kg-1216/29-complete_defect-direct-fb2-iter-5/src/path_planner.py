"""Grid-based path planning along the street network.

Streets are the grid lines whose x or y coordinate is a multiple of
``config.STREET_STEP``. Routes are built from axis-aligned segments so a
rider always moves horizontally or vertically, and the planner prefers
corners whose segments lie along streets.
"""

import config


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points.

    Args:
        a: (x, y) tuple.
        b: (x, y) tuple.

    Returns:
        Integer Manhattan distance.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street_coord(value):
    """Return True if a coordinate lies on a street grid line.

    Args:
        value: Integer coordinate.

    Returns:
        True when the coordinate is a multiple of the street step.
    """
    return value % config.STREET_STEP == 0


class PathPlanner:
    """Computes axis-aligned waypoint routes on the 800x800 map."""

    @staticmethod
    def clamp_point(point):
        """Clamp a point into the valid map range.

        Args:
            point: (x, y) tuple.

        Returns:
            (x, y) tuple with both values in 0..MAP_SIZE.
        """
        x = min(max(int(point[0]), 0), config.MAP_SIZE)
        y = min(max(int(point[1]), 0), config.MAP_SIZE)
        return (x, y)

    @staticmethod
    def on_street(point):
        """Return True if the point lies on at least one street line.

        Args:
            point: (x, y) tuple.

        Returns:
            Boolean.
        """
        return is_street_coord(point[0]) or is_street_coord(point[1])

    @classmethod
    def plan(cls, start, goal):
        """Plan a route from ``start`` to ``goal``.

        Special cases:
            * Same point: empty route.
            * Goal directly above/below/beside the start: straight line.
            * Otherwise two right-angle candidates are evaluated; the one
              whose segments lie on more street lines wins, ties favour
              horizontal-first movement.

        Args:
            start: (x, y) current position.
            goal: (x, y) destination.

        Returns:
            List of waypoints (x, y) excluding the start point and ending
            with the goal point. Empty when already at the goal.
        """
        start = cls.clamp_point(start)
        goal = cls.clamp_point(goal)
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [goal]
        horizontal_score = int(is_street_coord(sy)) + int(is_street_coord(gx))
        vertical_score = int(is_street_coord(sx)) + int(is_street_coord(gy))
        if horizontal_score >= vertical_score:
            return [(gx, sy), goal]
        return [(sx, gy), goal]

    @classmethod
    def plan_sequence(cls, start, stops):
        """Plan a continuous route through several destinations in order.

        Args:
            start: (x, y) starting position.
            stops: Iterable of (x, y) destinations (e.g. restaurant, customer).

        Returns:
            Concatenated list of waypoints.
        """
        points = []
        current = cls.clamp_point(start)
        for stop in stops:
            leg = cls.plan(current, stop)
            points.extend(leg)
            if leg:
                current = leg[-1]
        return points

    @staticmethod
    def route_length(start, points):
        """Return the total Manhattan length of a polyline.

        Args:
            start: (x, y) starting point of the polyline.
            points: Waypoints following the start point.

        Returns:
            Integer total length.
        """
        total = 0
        current = start
        for point in points:
            total += manhattan(current, point)
            current = point
        return total
