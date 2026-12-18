"""A* pathfinding with a priority queue and an admissible heuristic."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import SolveResult, make_result, validate_endpoints
from utils.grid import coerce_binary_maze, open_neighbors

HEURISTICS = ("manhattan", "euclidean")


def heuristic_value(name: str, a: Tuple[int, int], b: Tuple[int, int]) -> float:
    """Admissible and consistent estimate of the remaining cost from a to b."""
    dr = abs(a[0] - b[0])
    dc = abs(a[1] - b[1])
    if name == "euclidean":
        return math.hypot(dr, dc)
    return float(dr + dc)


class AStarSolver:
    """Finds an optimal (shortest) path using f = g + h ordering."""

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"Unsupported heuristic '{heuristic}'. Supported: {', '.join(HEURISTICS)}"
            )
        self.heuristic: str = heuristic
        self.priority_queue: List[tuple] = []
        self.visited: Optional[np.ndarray] = None

    def _h(self, node: Tuple[int, int], goal: Tuple[int, int]) -> float:
        return heuristic_value(self.heuristic, node, goal)

    def solve(self, maze_matrix, start_point, end_point) -> SolveResult:
        """Search for the optimal path from start_point to end_point.

        Raises:
            ValueError: on invalid maze, out-of-bounds or wall endpoints.
        """
        maze = coerce_binary_maze(maze_matrix)
        start, end = validate_endpoints(maze, start_point, end_point)
        open_mask = maze == 0

        began = time.perf_counter()
        g_cost: Dict[Tuple[int, int], int] = {start: 0}
        parent: Dict[Tuple[int, int], Optional[Tuple[int, int]]] = {start: None}
        closed = np.zeros(maze.shape, dtype=bool)
        counter = itertools.count()

        h0 = self._h(start, end)
        # Entries: (f, h, tie-breaker, node); lower h breaks ties toward the goal
        self.priority_queue = [(h0, h0, next(counter), start)]

        explored = 0
        found = False
        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(open_mask, node[0], node[1]):
                if closed[nb]:
                    continue
                tentative = g_cost[node] + 1
                if tentative < g_cost.get(nb, math.inf):
                    g_cost[nb] = tentative
                    parent[nb] = node
                    h = self._h(nb, end)
                    heapq.heappush(self.priority_queue, (tentative + h, h, next(counter), nb))

        self.visited = closed
        elapsed = time.perf_counter() - began
        return make_result(found, parent, end, explored, elapsed)
