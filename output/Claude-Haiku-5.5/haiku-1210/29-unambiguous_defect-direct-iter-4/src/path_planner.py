"""Grid-based path planning for the food delivery simulator.

The city is an 8x8 grid of 100x100 cells (an 800x800 unit map). Streets run
along the grid lines: every point whose x or y coordinate is a multiple of the
cell size lies on the road network. Intersections (both coordinates multiples
of the cell size) form the nodes of the routing graph; restaurants and
customers are always located on intersections.

Routes are computed with Dijkstra's algorithm on the street graph with a small
turn penalty, so the planner prefers straight streets and few right-angle turns.
"""

import heapq
import itertools
import logging
from typing import List, Optional, Sequence, Tuple

import config

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))
TURN_PENALTY = 0.25


class PathPlanner:
    """Plans axis-aligned routes along the street network.

    Attributes:
        map_size: Side length of the map in units.
        cell_size: Side length of one grid cell in units.
        steps: Number of cells along one map side (8 by default).
        nodes: All intersections of the street grid.
    """

    def __init__(self, map_size: Optional[int] = None, cell_size: Optional[int] = None) -> None:
        """Create a planner for the configured street grid.

        Args:
            map_size: Optional override of the map side length.
            cell_size: Optional override of the cell side length.
        """
        self.map_size = int(map_size if map_size is not None else config.setting("map_size"))
        self.cell_size = int(cell_size if cell_size is not None else config.setting("cell_size"))
        self.steps = self.map_size // self.cell_size
        self.nodes: List[Point] = [
            (i * self.cell_size, j * self.cell_size)
            for i in range(self.steps + 1)
            for j in range(self.steps + 1)
        ]
        self._node_set = set(self.nodes)

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point as (x, y).
            b: Second point as (x, y).

        Returns:
            The sum of absolute coordinate differences.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True when the point lies inside the map."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True when the point is a street intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def is_on_road(self, x: int, y: int) -> bool:
        """Return True when the point lies on a street."""
        return self.in_bounds(x, y) and (x % self.cell_size == 0 or y % self.cell_size == 0)

    def nearest_intersection(self, x: int, y: int) -> Point:
        """Snap an arbitrary point to the nearest intersection inside the map."""
        cell = self.cell_size
        nx = min(self.map_size, max(0, int(x / cell + 0.5) * cell))
        ny = min(self.map_size, max(0, int(y / cell + 0.5) * cell))
        return nx, ny

    def candidate_nodes(self, x: int, y: int) -> List[Point]:
        """Return the intersections a rider at (x, y) can leave from.

        A point on a street between two intersections may reach either end of
        that street segment. Intersections return themselves.
        """
        cell = self.cell_size
        if self.is_intersection(x, y):
            return [(x, y)]
        if x % cell == 0:
            low = (x, (y // cell) * cell)
            high = (x, min(self.map_size, (y // cell + 1) * cell))
            return [low, high]
        if y % cell == 0:
            low = ((x // cell) * cell, y)
            high = (min(self.map_size, (x // cell + 1) * cell), y)
            return [low, high]
        return [self.nearest_intersection(x, y)]

    def neighbors(self, node: Point) -> List[Point]:
        """Return the intersections directly connected to ``node`` by a street."""
        result = []
        for dx, dy in DIRECTIONS:
            nxt = (node[0] + dx * self.cell_size, node[1] + dy * self.cell_size)
            if nxt in self._node_set:
                result.append(nxt)
        return result

    def shortest_path(self, start: Point, goal: Point) -> List[Point]:
        """Find the cheapest street path between two intersections.

        Args:
            start: Starting intersection.
            goal: Destination intersection.

        Returns:
            Intersections visited after ``start`` up to and including ``goal``.
            An empty list is returned when start equals goal or no path exists.
        """
        if start == goal:
            return []
        counter = itertools.count()
        heap = [(0.0, next(counter), start, -1, [])]
        visited = set()
        while heap:
            cost, _, node, dir_idx, path = heapq.heappop(heap)
            if node == goal:
                return path
            key = (node, dir_idx)
            if key in visited:
                continue
            visited.add(key)
            for idx, (dx, dy) in enumerate(DIRECTIONS):
                nxt = (node[0] + dx * self.cell_size, node[1] + dy * self.cell_size)
                if nxt not in self._node_set:
                    continue
                turn = TURN_PENALTY if dir_idx != -1 and dir_idx != idx else 0.0
                heapq.heappush(heap, (cost + 1.0 + turn, next(counter), nxt, idx, path + [nxt]))
        logger.warning("No street path found from %s to %s.", start, goal)
        return []

    def plan_route(self, pos: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan waypoints from an arbitrary road position to a goal intersection.

        Args:
            pos: Current position (x, y), on a street.
            goal: Destination intersection (x, y).

        Returns:
            Waypoints to visit in order, excluding the current position.
            Consecutive waypoints always differ in exactly one coordinate.
        """
        pos_t = (int(pos[0]), int(pos[1]))
        goal_t = (int(goal[0]), int(goal[1]))
        if pos_t == goal_t:
            return []
        best = None
        for start_node in self.candidate_nodes(pos_t[0], pos_t[1]):
            approach = self.manhattan(pos_t, start_node)
            if start_node == goal_t:
                path: List[Point] = []
            else:
                path = self.shortest_path(start_node, goal_t)
                if not path:
                    continue
            cost = approach + self.cell_size * len(path)
            if best is None or cost < best[0]:
                best = (cost, start_node, path)
        if best is None:
            logger.warning("Falling back to direct waypoint from %s to %s.", pos_t, goal_t)
            return [goal_t]
        _, start_node, path = best
        route: List[Point] = [] if start_node == pos_t else [start_node]
        return route + path

    def spawn_point(self, rider_id: int) -> Point:
        """Return a deterministic road intersection for a newly created rider.

        Args:
            rider_id: Rider identifier (1-based).

        Returns:
            An intersection; consecutive IDs are spread across the map.
        """
        index = (max(0, rider_id - 1) * 7) % len(self.nodes)
        return self.nodes[index]

    def path_length(self, points: Sequence[Point], start: Sequence[int]) -> int:
        """Return the total Manhattan length of a waypoint sequence.

        Args:
            points: Waypoints in visiting order.
            start: Point the sequence starts from.

        Returns:
            Total travelled distance in units.
        """
        total = 0
        prev = (int(start[0]), int(start[1]))
        for point in points:
            total += self.manhattan(prev, point)
            prev = point
        return total
