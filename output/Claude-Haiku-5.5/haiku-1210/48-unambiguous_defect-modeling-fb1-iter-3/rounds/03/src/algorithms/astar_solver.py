"""A* pathfinding with Manhattan or Euclidean heuristics."""
from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Any, Dict, List, Tuple

import numpy as np

from utils.grid_utils import (
    Coord,
    build_search_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)

SUPPORTED_HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Heuristic best-first search returning an optimal path.

    Both supported heuristics are admissible and consistent for unit-cost
    4-connected grids, so the returned path has the same length as BFS.
    Ties on f-score are broken in favour of the smaller heuristic value
    (nodes closer to the goal), which keeps the explored set small.
    """

    def __init__(self, heuristic: str = "manhattan") -> None:
        name = str(heuristic).lower()
        if name not in SUPPORTED_HEURISTICS:
            raise ValueError(
                f"unsupported heuristic {heuristic!r}; expected one of {SUPPORTED_HEURISTICS}"
            )
        self.heuristic = name
        self.g_scores = None
        self.priority_queue: List[Tuple[float, float, int, Coord]] = []

    def _h(self, node: Coord, goal: Coord) -> float:
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic == "euclidean":
            return math.hypot(d_row, d_col)
        return float(d_row + d_col)

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for an optimal path. Returns a standard search result dictionary."""
        started = time.perf_counter()
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, time.perf_counter() - started, error=str(exc))

        self.g_scores = np.full(maze.shape, np.inf, dtype=np.float64)
        self.g_scores[start] = 0.0
        closed = np.zeros(maze.shape, dtype=bool)
        parents = {start: None}
        counter = itertools.count()
        h_start = self._h(start, end)
        # Heap entries: (f, h, tie-breaker, node)
        heap: List[Tuple[float, float, int, Coord]] = [(h_start, h_start, next(counter), start)]
        self.priority_queue = heap

        explored = 0
        found = False
        while heap:
            _, _, _, node = heapq.heappop(heap)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            g_node = self.g_scores[node]
            for nb in open_neighbors(maze, node):
                if closed[nb]:
                    continue
                tentative = g_node + 1.0
                if tentative < self.g_scores[nb]:
                    self.g_scores[nb] = tentative
                    parents[nb] = node
                    h_nb = self._h(nb, end)
                    heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

        path = reconstruct_path(parents, end) if found else []
        return build_search_result(found, path, explored, time.perf_counter() - started)
