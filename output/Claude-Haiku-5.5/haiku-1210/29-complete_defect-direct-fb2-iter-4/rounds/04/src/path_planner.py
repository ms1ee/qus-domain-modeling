"""Grid-based path planning with a preference for streets.

Streets are the grid lines at multiples of ``CELL_SIZE``. Routes are made
of axis-aligned segments, so the rider always moves horizontally or
vertically. A rider located directly above or below its target uses a
straight-line special case.
"""

import config


class PathPlanner:
    """Compute axis-aligned routes on the 800x800 grid."""

    def __init__(self, map_size=None, cell_size=None):
        """Create a planner.

        Args:
            map_size: Map width/height in units (defaults to config).
            cell_size: Grid cell size in units (defaults to config).
        """
        self.map_size = map_size or config.MAP_SIZE
        self.cell_size = cell_size or config.CELL_SIZE

    def street_lines_near(self, value):
        """Return the street lines a coordinate can reach directly.

        If the value already lies on a street it is returned alone.
        Otherwise the two surrounding street lines are returned.

        Args:
            value: Coordinate along one axis.

        Returns:
            Sorted list of street coordinates.
        """
        if value % self.cell_size == 0:
            return [value]
        lower = (value // self.cell_size) * self.cell_size
        upper = min(lower + self.cell_size, self.map_size)
        return sorted({lower, upper})

    @staticmethod
    def is_straight(start, goal):
        """Return True if the goal is directly above/below or beside start.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination.

        Returns:
            Boolean indicating the straight-line special case.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    @staticmethod
    def path_length(start, waypoints):
        """Return the total Manhattan length of a waypoint chain.

        Args:
            start: ``(x, y)`` starting point.
            waypoints: Ordered list of ``(x, y)`` points.

        Returns:
            Integer length in units.
        """
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    @staticmethod
    def _clean(start, points):
        """Remove consecutive duplicate points from a waypoint chain."""
        cleaned = []
        previous = start
        for point in points:
            if point != previous:
                cleaned.append(point)
                previous = point
        return cleaned

    def plan(self, start, goal):
        """Plan a route from ``start`` to ``goal``.

        Street-based candidates (horizontal street first, or vertical
        street first) are generated and the shortest one is returned.
        Straight-line targets use the special case.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination.

        Returns:
            List of waypoints ending at ``goal`` (start excluded). Empty
            if start equals goal.
        """
        sx, sy = start
        gx, gy = goal
        if start == goal:
            return []
        if self.is_straight(start, goal):
            return [goal]

        candidates = []
        for street_y in self.street_lines_near(sy):
            candidates.append([(sx, street_y), (gx, street_y), (gx, gy)])
        for street_x in self.street_lines_near(sx):
            candidates.append([(street_x, sy), (street_x, gy), (gx, gy)])

        best = None
        best_length = None
        for candidate in candidates:
            path = self._clean(start, candidate)
            length = self.path_length(start, path)
            if best_length is None or length < best_length:
                best, best_length = path, length
        return best if best is not None else [goal]
