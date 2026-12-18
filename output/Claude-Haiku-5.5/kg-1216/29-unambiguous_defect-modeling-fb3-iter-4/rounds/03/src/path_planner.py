"""Grid-based path planning over the city street network.

Streets are the grid lines of the 800x800 map (every coordinate that is a
multiple of 100). Restaurants, customers and rider stops are street
junctions (points where both coordinates are multiples of 100). Routes are
computed with Dijkstra's algorithm on the junction graph, where a right-angle
turn costs slightly more than going straight, so routes prefer straight
streets and few turns.
"""

import heapq
import logging
import math
from typing import List, Sequence, Tuple

from config import CELL_SIZE, GRID_CELLS, MAP_SIZE

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

DIRECTIONS = ((CELL_SIZE, 0), (-CELL_SIZE, 0), (0, CELL_SIZE), (0, -CELL_SIZE))
STEP_COST = 2
TURN_COST = 1


class PathPlanner:
    """Compute street-only routes between junctions on the 8x8 grid.

    Attributes:
        algorithm: Human-readable name of the planning algorithm.
    """

    algorithm = "dijkstra-street-graph"

    @staticmethod
    def is_in_bounds(x: int, y: int) -> bool:
        """Return True when the point lies inside the 0-800 map."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @classmethod
    def is_intersection(cls, x: int, y: int) -> bool:
        """Return True when the point is a street junction."""
        return cls.is_in_bounds(x, y) and x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @classmethod
    def is_on_road(cls, x: int, y: int) -> bool:
        """Return True when the point lies on any street (grid line)."""
        return cls.is_in_bounds(x, y) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)

    @staticmethod
    def nearest_road_point(x: int, y: int) -> Point:
        """Move an off-road point to the nearest horizontal street.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.

        Returns:
            A point that lies on a road, clamped to the map bounds.
        """
        x = min(max(int(x), 0), MAP_SIZE)
        y = min(max(int(y), 0), MAP_SIZE)
        if x % CELL_SIZE == 0 or y % CELL_SIZE == 0:
            return (x, y)
        snapped_y = int(round(y / CELL_SIZE)) * CELL_SIZE
        return (x, min(max(snapped_y, 0), MAP_SIZE))

    @staticmethod
    def grid_cell(x: int, y: int) -> Point:
        """Return the (column, row) index of the 100x100 cell for a point.

        Points on the far edge (800) are attributed to the last cell.
        """
        return (min(x // CELL_SIZE, GRID_CELLS - 1), min(y // CELL_SIZE, GRID_CELLS - 1))

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Find the preferred street route from ``start`` to ``goal``.

        Args:
            start: Junction coordinates of the origin.
            goal: Junction coordinates of the destination.

        Returns:
            Ordered list of junctions visited after ``start`` and ending at
            ``goal``. An empty list is returned when start equals goal.

        Raises:
            ValueError: If an endpoint is not a street junction or no route
                exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not self.is_intersection(*start) or not self.is_intersection(*goal):
            raise ValueError(f"Route endpoints must be street junctions: {start} -> {goal}")
        if start == goal:
            return []

        root = (start[0], start[1], -1)
        best = {root: 0}
        parent = {}
        heap = [(0, start[0], start[1], -1)]
        end_state = None

        while heap:
            cost, x, y, direction = heapq.heappop(heap)
            state = (x, y, direction)
            if cost > best.get(state, math.inf):
                continue
            if (x, y) == goal:
                end_state = state
                break
            for new_dir, (dx, dy) in enumerate(DIRECTIONS):
                nx, ny = x + dx, y + dy
                if not self.is_intersection(nx, ny):
                    continue
                turn = TURN_COST if direction != -1 and direction != new_dir else 0
                new_cost = cost + STEP_COST + turn
                new_state = (nx, ny, new_dir)
                if new_cost < best.get(new_state, math.inf):
                    best[new_state] = new_cost
                    parent[new_state] = state
                    heapq.heappush(heap, (new_cost, nx, ny, new_dir))

        if end_state is None:
            raise ValueError(f"No route found from {start} to {goal}")

        nodes: List[Point] = []
        state = end_state
        while state != root:
            nodes.append((state[0], state[1]))
            state = parent[state]
        nodes.reverse()
        return nodes

    def distance(self, start: Sequence[int], goal: Sequence[int]) -> int:
        """Return the street distance in units between two junctions."""
        start = (int(start[0]), int(start[1]))
        route = [start] + self.plan(start, goal)
        return self.route_length(route)

    @staticmethod
    def route_length(nodes: Sequence[Point]) -> int:
        """Sum the Manhattan distances between consecutive route nodes.

        Args:
            nodes: Ordered route nodes, including the starting node.

        Returns:
            Total length in map units.
        """
        total = 0
        for (x1, y1), (x2, y2) in zip(nodes, nodes[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total
