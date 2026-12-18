"""Grid-based path planning with street preference and special cases."""

import logging

from grid_map import GridMap

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans axis-aligned routes on the street grid.

    Routes consist of waypoints. Each leg between consecutive waypoints is
    horizontal or vertical, so movement always follows a right-angle path.
    When start and goal share a coordinate (the target is directly above,
    below, left or right), a single straight leg is used.
    """

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map (GridMap, optional): Map used for street detection.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()

    def plan(self, start, goal):
        """Plan a route from start to goal.

        When two L-shaped routes exist, the one whose legs run along more
        street lines is preferred. Ties prefer horizontal-first movement.

        Args:
            start (tuple[int, int]): Current position.
            goal (tuple[int, int]): Destination position.

        Returns:
            list[tuple[int, int]]: Waypoints ending at goal; empty if already there.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            # Directly above/below or left/right of the target: straight leg.
            return [(gx, gy)]

        street = self.grid_map.is_street_line
        horizontal_score = int(street(sy)) + int(street(gx))
        vertical_score = int(street(sx)) + int(street(gy))
        corner = (gx, sy) if horizontal_score >= vertical_score else (sx, gy)
        return [corner, (gx, gy)]

    def plan_route(self, start, stops):
        """Plan a continuous route through several stops in order.

        Args:
            start (tuple[int, int]): Starting position.
            stops (list[tuple[int, int]]): Ordered destinations.

        Returns:
            list[tuple[int, int]]: Combined waypoint list.
        """
        route = []
        current = start
        for stop in stops:
            route.extend(self.plan(current, stop))
            current = stop
        return route
