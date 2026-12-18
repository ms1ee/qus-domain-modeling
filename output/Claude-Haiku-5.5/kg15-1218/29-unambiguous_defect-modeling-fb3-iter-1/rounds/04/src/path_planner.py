"""Grid-based path planning that prioritises travel along streets."""

import logging
from collections import deque

from grid_map import GridMap, manhattan

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans shortest street-following routes.

    Streets lie on grid lines (x or y a multiple of 100). Locations that
    customers and restaurants use are intersections (both coordinates a
    multiple of 100). A rider may stand at a cell centre or anywhere else off
    the grid lines; ``plan_from`` first moves it along one axis onto a street
    and then follows streets to the destination.

    Routes only use axis-aligned segments, so every turn is a right-angle
    turn and every leg is a straight-line movement.
    """

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map: Optional ``GridMap``; a default 800x800 map is used
                when omitted.
        """
        self.grid_map = grid_map or GridMap()
        self.algorithm = "BFS along streets"

    def is_on_street(self, point):
        """Return True if ``point`` lies on a street (a grid line)."""
        return self.grid_map.is_road(*point)

    def exits(self, point):
        """Return the intersections a point on a street can drive to.

        Args:
            point: (x, y) point that lies on a street.

        Returns:
            ``[point]`` if it is already an intersection, otherwise the one or
            two intersections bounding the street segment it lies on.

        Raises:
            ValueError: If the point is not on any street.
        """
        x, y = point
        cell = self.grid_map.cell_size
        if self.grid_map.is_intersection(x, y):
            return [(x, y)]
        if y % cell == 0 and self.grid_map.in_bounds(x, y):
            low = (x // cell) * cell
            candidates = [(low, y), (low + cell, y)]
        elif x % cell == 0 and self.grid_map.in_bounds(x, y):
            low = (y // cell) * cell
            candidates = [(x, low), (x, low + cell)]
        else:
            raise ValueError(f"point {point} is not on a street")
        return [c for c in candidates if self.grid_map.is_intersection(*c)]

    def plan(self, start, goal, blocked=None):
        """Return the list of intersections from ``start`` to ``goal``.

        Args:
            start: (x, y) intersection where the route begins.
            goal: (x, y) intersection where the route ends.
            blocked: Optional collection of intersections to avoid. If the
                goal cannot be reached without them, the planner falls back
                to an unrestricted route (avoiding deadlock).

        Returns:
            A list of (x, y) tuples starting with ``start`` and ending with
            ``goal``. A single-element list is returned when they are equal.

        Raises:
            ValueError: If either endpoint is not an intersection or the
                goal is unreachable.
        """
        start = tuple(start)
        goal = tuple(goal)
        for node in (start, goal):
            if not self.grid_map.is_intersection(*node):
                raise ValueError(f"point {node} is not a street intersection")
        if start == goal:
            return [start]

        avoid = set(blocked or ()) - {start, goal}
        came_from = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for nxt in self.grid_map.neighbors(current):
                if nxt in came_from or nxt in avoid:
                    continue
                came_from[nxt] = current
                queue.append(nxt)

        if goal not in came_from:
            if avoid:
                logger.debug("no route avoiding blocked nodes; relaxing")
                return self.plan(start, goal)
            raise ValueError(f"no route from {start} to {goal}")

        path = []
        node = goal
        while node is not None:
            path.append(node)
            node = came_from[node]
        path.reverse()
        return path

    def plan_from(self, point, goal, blocked=None):
        """Plan a route from any point (intersection, street or cell centre).

        Args:
            point: (x, y) current position of a rider.
            goal: (x, y) intersection destination.
            blocked: Optional collection of intersections to avoid.

        Returns:
            A list of points starting with ``point``, followed by the planned
            intersections. ``point`` is included even when it is not an
            intersection.
        """
        point = tuple(point)
        if self.grid_map.is_intersection(*point):
            return self.plan(point, goal, blocked)
        if not self.is_on_street(point):
            return self._plan_from_off_street(point, goal, blocked)
        best = None
        for exit_node in self.exits(point):
            sub_path = self.plan(exit_node, goal, blocked)
            cost = manhattan(point, exit_node) + self.path_length(sub_path)
            if best is None or cost < best[0]:
                best = (cost, [point] + sub_path)
        return best[1]

    def _plan_from_off_street(self, point, goal, blocked):
        """Move a point off the grid lines axis-aligned onto a street first."""
        x, y = point
        cell = self.grid_map.cell_size
        low_x = (x // cell) * cell
        low_y = (y // cell) * cell
        access_points = [
            (x, low_y), (x, low_y + cell),
            (low_x, y), (low_x + cell, y),
        ]
        best = None
        for street_point in access_points:
            if not self.grid_map.in_bounds(*street_point):
                continue
            sub_path = self.plan_from(street_point, goal, blocked)
            cost = manhattan(point, street_point) + self.path_length(sub_path)
            if best is None or cost < best[0]:
                best = (cost, [point] + sub_path)
        if best is None:
            raise ValueError(f"no street access from {point}")
        return best[1]

    @staticmethod
    def path_length(path):
        """Return the total Manhattan length of a path of points."""
        return sum(abs(a[0] - b[0]) + abs(a[1] - b[1])
                   for a, b in zip(path, path[1:]))

    @staticmethod
    def alignment(point, target):
        """Describe where ``point`` sits relative to ``target``.

        Returns:
            "above" or "below" when both share an x coordinate, "right" or
            "left" when they share a y coordinate, otherwise None. Returns
            None when the two points are identical.
        """
        if point == target:
            return None
        if point[0] == target[0]:
            return "above" if point[1] > target[1] else "below"
        if point[1] == target[1]:
            return "right" if point[0] > target[0] else "left"
        return None
