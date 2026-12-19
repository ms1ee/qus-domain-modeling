"""Grid-based path planning on the street network.

The planner performs a breadth-first search over road-network nodes. Because
edges only connect nodes that lie on the same street, every computed route
follows streets and uses right-angle turns where needed.
"""

import logging
from collections import deque
from typing import Dict, Iterable, List, Optional, Set, Tuple

from grid_map import Map, Point

logger = logging.getLogger("dispatch.path")


class PathPlanner:
    """Plans street-following routes on the grid map.

    Attributes:
        map: The Map instance describing the street network.
    """

    def __init__(self, grid_map: Optional[Map] = None) -> None:
        self.map = grid_map or Map()

    def spawn_point(self, rider_id: int) -> Point:
        """Return a deterministic starting location on an interior street.

        A suitable starting location lies on a street (exactly one coordinate
        is a multiple of 100, so it is not an intersection and not a
        restaurant/customer cell centre) and away from the map boundary.

        Args:
            rider_id: Identifier of the rider being created.

        Returns:
            A road-network node used as the initial position.
        """
        cell = self.map.cell_size
        width, height = self.map.width, self.map.height
        nodes = []
        for x, y in self.map.road_nodes():
            on_x_line = x % cell == 0
            on_y_line = y % cell == 0
            if on_x_line == on_y_line:
                continue  # intersections (both) are excluded
            if x <= 0 or y <= 0 or x >= width or y >= height:
                continue  # map boundary streets are excluded
            nodes.append((x, y))
        if not nodes:
            return self.map.road_nodes()[0]
        return nodes[rider_id % len(nodes)]

    def plan_route(self, start: Point, goal: Point,
                   avoid: Optional[Iterable[Point]] = None) -> Optional[List[Point]]:
        """Compute the shortest street route from ``start`` to ``goal``.

        Args:
            start: Starting road node.
            goal: Destination road node.
            avoid: Optional nodes to avoid (used for conflict avoidance). The
                goal itself is always allowed.

        Returns:
            A list of nodes from start to goal inclusive, or None when no
            route exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return [start]
        if not (self.map.is_road(*start) and self.map.is_road(*goal)):
            return None

        blocked: Set[Point] = set(avoid or ())
        prev: Dict[Point, Optional[Point]] = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for neighbor in self.map.neighbors(current):
                if neighbor in prev:
                    continue
                if neighbor in blocked and neighbor != goal:
                    continue
                prev[neighbor] = current
                queue.append(neighbor)

        if goal not in prev:
            logger.debug("No route from %s to %s", start, goal)
            return None

        path: List[Point] = []
        node: Optional[Point] = goal
        while node is not None:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path

    @staticmethod
    def path_length(path: List[Point]) -> int:
        """Return the total Manhattan length of a route in units."""
        return sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(path, path[1:]))

    @staticmethod
    def is_directly_above_or_below(pos: Point, target: Point) -> bool:
        """Return True when ``pos`` shares the target's column but not its point.

        This is the special approach case where the rider moves straight up
        or down a street towards the target.
        """
        return pos[0] == target[0] and pos[1] != target[1]
