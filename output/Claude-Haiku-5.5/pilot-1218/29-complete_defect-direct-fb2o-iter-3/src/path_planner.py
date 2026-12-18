"""Grid-based, street-first path planning.

Routes are sequences of axis-aligned waypoints. Movement prefers the street
network (grid lines at multiples of 100): a rider first moves to the nearest
street, travels along streets to the street nearest the destination, and then
moves to the destination cell centre. A destination that lies directly above
or below (same x or y) is reached by a straight line.
"""

import math

from grid import CELL_SIZE, MAP_SIZE


class PathPlanner:
    """Static helpers for computing and measuring routes."""

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def nearest_street(value):
        """Return the nearest street line coordinate to ``value``.

        Street lines are multiples of 100 in the range 0-800. Ties round up.
        """
        street = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
        return max(0, min(MAP_SIZE, street))

    @classmethod
    def plan(cls, start, goal):
        """Plan a street-first route from ``start`` to ``goal``.

        Args:
            start: Current point ``(x, y)``.
            goal: Destination point ``(x, y)``.

        Returns:
            List of waypoints excluding ``start`` and ending with ``goal``.
            An empty list means no movement is needed.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        # Special case: directly above/below or beside the target.
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]

        sx, sy = start
        gx, gy = goal
        street_x_start = cls.nearest_street(sx)
        street_y_goal = cls.nearest_street(gy)
        street_x_goal = cls.nearest_street(gx)

        candidates = [
            (street_x_start, sy),     # reach a vertical street
            (street_x_start, street_y_goal),  # travel along it
            (street_x_goal, street_y_goal),   # travel along horizontal street
            (street_x_goal, gy),      # leave the street near the goal
            goal,                     # enter the destination cell
        ]
        points = [start]
        for point in candidates:
            if point != points[-1]:
                points.append(point)
        return points[1:]

    @classmethod
    def plan_route(cls, start, stops):
        """Plan a continuous route visiting ``stops`` in order.

        Used for multi-destination routes such as restaurant then customer.

        Returns:
            Waypoints after ``start``, ending at the last stop.
        """
        points = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            stop = (int(stop[0]), int(stop[1]))
            points.extend(cls.plan(current, stop))
            current = stop
        return points

    @classmethod
    def path_length(cls, start, points):
        """Return the total Manhattan length of a waypoint sequence."""
        total = 0
        previous = (int(start[0]), int(start[1]))
        for point in points:
            total += cls.manhattan(previous, point)
            previous = point
        return total

    @staticmethod
    def estimate_ticks(distance, speed):
        """Return the number of ticks needed to cover ``distance``."""
        return int(math.ceil(distance / max(1, speed)))
