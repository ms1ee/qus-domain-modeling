"""Grid-based path planning that prioritizes streets."""

import logging
from collections import deque

from grid_map import GridMap

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plan right-angle routes along streets using breadth-first search.

    Attributes:
        grid_map (GridMap): The street grid the planner operates on.
    """

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map (GridMap | None): Map to plan on; a default 8x8 map is
                created when omitted.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()

    @staticmethod
    def manhattan(a, b):
        """Compute the Manhattan distance between two points.

        Args:
            a (tuple[int, int]): First point.
            b (tuple[int, int]): Second point.

        Returns:
            int: Manhattan distance.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def path_length(cls, start, path):
        """Compute the total travelled length along a sequence of points.

        Args:
            start (tuple[int, int]): Starting point.
            path (list[tuple[int, int]]): Ordered waypoints.

        Returns:
            int: Total Manhattan length.
        """
        total = 0
        current = start
        for point in path:
            total += cls.manhattan(current, point)
            current = point
        return total

    def access_points(self, center):
        """Return road access points for a restaurant/customer cell center.

        Args:
            center (tuple[int, int]): Cell center coordinates.

        Returns:
            list[tuple[int, int]]: Candidate road nodes next to the center.
        """
        return self.grid_map.access_points(center[0], center[1])

    def find_path(self, start, goals):
        """Find the shortest street path from ``start`` to any goal node.

        Args:
            start (tuple[int, int]): Current road node of the rider.
            goals (iterable[tuple[int, int]]): Acceptable destination nodes.

        Returns:
            list[tuple[int, int]] | None: Waypoints after ``start`` ending at
            the reached goal (empty if already at a goal), or None when no
            path exists.
        """
        start = (int(start[0]), int(start[1]))
        goal_set = set(goals)
        if not goal_set:
            return None
        if not self.grid_map.is_road(*start):
            logger.warning("Start point %s is not on a road", start)
            return None
        if start in goal_set:
            return []
        parent = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in self.grid_map.neighbors(*current):
                if nxt in parent:
                    continue
                parent[nxt] = current
                if nxt in goal_set:
                    return self._reconstruct(parent, nxt, start)
                queue.append(nxt)
        return None

    @staticmethod
    def _reconstruct(parent, end, start):
        """Rebuild a path from a BFS parent map.

        Args:
            parent (dict): Mapping from node to predecessor.
            end (tuple[int, int]): Final node of the path.
            start (tuple[int, int]): Start node (excluded from the result).

        Returns:
            list[tuple[int, int]]: Path from just after start up to end.
        """
        path = []
        node = end
        while node != start:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path
