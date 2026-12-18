"""Grid-based path planning that prioritises travel along streets.

The map is an 800x800 coordinate system divided into 100x100 cells. Grid
lines (points where ``x % 100 == 0`` or ``y % 100 == 0``) are streets.
Routes are axis-aligned: every waypoint shares either its x or its y
coordinate with the previous point, so a rider always moves in straight
horizontal or vertical segments. A rider that starts on a road that is not
a street (both coordinates off the grid lines) first moves to the nearest
street line.
"""

import math

GRID_CELL_SIZE = 100
MAP_SIZE = 800
GRID_DIMENSION = 8


class PathPlanner:
    """Plans right-angle routes along the street grid.

    Attributes:
        grid_size: Number of cells per map side (8 for the 800x800 map).
    """

    def __init__(self, grid_size=GRID_DIMENSION):
        """Create a planner.

        Args:
            grid_size: Number of grid cells per side of the map.
        """
        self.grid_size = grid_size

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a street grid line."""
        return x % GRID_CELL_SIZE == 0 or y % GRID_CELL_SIZE == 0

    @staticmethod
    def is_intersection(x, y):
        """Return True if the point is a cell corner (street crossing)."""
        return x % GRID_CELL_SIZE == 0 and y % GRID_CELL_SIZE == 0

    @staticmethod
    def is_valid_point(x, y):
        """Return True if the point lies inside the map boundaries."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def nearest_street_coord(value):
        """Return the grid line (multiple of 100) nearest to ``value``.

        Ties round upwards, and the result is clamped to the map.
        """
        line = int(value / GRID_CELL_SIZE + 0.5) * GRID_CELL_SIZE
        return min(max(line, 0), MAP_SIZE)

    def plan(self, start, goal):
        """Plan a street-following route from ``start`` to ``goal``.

        Special cases:
            * Start and goal coincide: empty route.
            * Start off the street grid: first a short leg to the nearest
              horizontal street line.
            * Goal directly above/below or left/right of the start: a single
              straight segment.
            * Otherwise an L-shaped route is produced. If the start lies on a
              horizontal street the horizontal leg is taken first; else if it
              lies on a vertical street the vertical leg is taken first.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination point.

        Returns:
            List of ``(x, y)`` waypoints, excluding the start and including
            the goal. Empty if no movement is needed.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        waypoints = []
        if not self.is_on_street(sx, sy):
            sy = self.nearest_street_coord(sy)
            waypoints.append((sx, sy))
        if (sx, sy) == (gx, gy):
            return waypoints
        if sx == gx or sy == gy:
            waypoints.append((gx, gy))
            return waypoints
        if sy % GRID_CELL_SIZE == 0:
            corner = (gx, sy)
        elif sx % GRID_CELL_SIZE == 0:
            corner = (sx, gy)
        else:
            corner = (gx, sy)
        waypoints.extend([corner, (gx, gy)])
        return waypoints

    def plan_multi(self, start, stops):
        """Plan one continuous route through several destinations in order.

        Args:
            start: ``(x, y)`` starting point.
            stops: Ordered iterable of ``(x, y)`` destinations.

        Returns:
            Concatenated list of waypoints for all legs.
        """
        route = []
        position = start
        for stop in stops:
            route.extend(self.plan(position, stop))
            position = stop
        return route

    @staticmethod
    def route_length(start, waypoints):
        """Return the total Manhattan length of a route.

        Args:
            start: ``(x, y)`` starting point of the route.
            waypoints: Waypoints as returned by :meth:`plan`.

        Returns:
            Integer length in map units.
        """
        total = 0
        position = start
        for point in waypoints:
            total += abs(point[0] - position[0]) + abs(point[1] - position[1])
            position = point
        return total

    @staticmethod
    def estimated_ticks(distance, speed):
        """Return the number of ticks needed to cover ``distance``.

        Args:
            distance: Route length in map units.
            speed: Rider speed in units per tick.

        Returns:
            Non-negative integer number of ticks (0 if speed is not positive).
        """
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
