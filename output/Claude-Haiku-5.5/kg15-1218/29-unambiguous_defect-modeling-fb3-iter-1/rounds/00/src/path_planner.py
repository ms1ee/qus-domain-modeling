"""Grid-based path planning that prioritises travel along streets."""

import logging
from collections import deque

from grid_map import GridMap

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans shortest street-following routes between intersections.

    Routes only use axis-aligned street segments, so every turn is a
    right-angle turn and every leg is a straight-line movement.
    """

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map: Optional ``GridMap``; a default 800x800 map is used
                when omitted.
        """
        self.grid_map = grid_map or GridMap()
        self.algorithm = "BFS along streets"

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

    @staticmethod
    def path_length(path):
        """Return the total Manhattan length of a path of intersections."""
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
