"""Grid-based path planning for riders moving along city streets.

Streets are the grid lines at multiples of GRID_CELL (100 units). Routes
are built from axis-aligned segments only (right-angle turns and straight
movement). Among the two possible single-corner routes the planner picks
the one whose segments lie on streets as often as possible.
"""

import math

import constants as C

Point = tuple


class PathPlanner:
    """Computes Manhattan routes that prefer street segments."""

    @staticmethod
    def is_street(value):
        """Return 1 if a coordinate value lies on a street line, else 0.

        Args:
            value: A single coordinate (x or y).
        """
        return int(value % C.GRID_CELL == 0)

    @staticmethod
    def on_street(point):
        """Return True if the point lies on a street (x or y on a grid line).

        Args:
            point: (x, y) tuple.
        """
        return point[0] % C.GRID_CELL == 0 or point[1] % C.GRID_CELL == 0

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def _check(self, point):
        """Validate that a point is an in-bounds (x, y) pair."""
        x, y = point
        if not (0 <= x <= C.MAP_SIZE and 0 <= y <= C.MAP_SIZE):
            raise ValueError(f"point {point} is outside the map")
        return (int(x), int(y))

    def plan(self, start, goal):
        """Plan a route from start to goal.

        Special case: when start and goal share an x or y coordinate the
        rider is directly above/below (or beside) the target and moves in a
        straight line.

        Args:
            start: Current (x, y) position.
            goal: Target (x, y) position.

        Returns:
            List of waypoints after start, ending with goal. Empty if the
            rider is already at the goal.
        """
        start = self._check(start)
        goal = self._check(goal)
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [goal]
        horizontal_first = (gx, sy)
        vertical_first = (sx, gy)
        score_h = self.is_street(sy) + self.is_street(gx)
        score_v = self.is_street(sx) + self.is_street(gy)
        corner = horizontal_first if score_h >= score_v else vertical_first
        return [corner, goal]

    def plan_route(self, start, stops):
        """Plan a continuous multi-destination route through several stops.

        Args:
            start: Starting (x, y) position.
            stops: Ordered list of (x, y) destinations, e.g. restaurant then
                customer.

        Returns:
            Concatenated waypoint list (start itself is not included).
        """
        points = []
        current = start
        for stop in stops:
            points.extend(self.plan(current, stop))
            current = stop
        return points

    def route_length(self, start, waypoints):
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in waypoints:
            total += self.manhattan(current, point)
            current = point
        return total

    @staticmethod
    def estimate_ticks(distance, speed):
        """Return the number of ticks needed to cover distance at speed.

        Args:
            distance: Route length in units.
            speed: Units travelled per tick (must be positive).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(distance / speed)
