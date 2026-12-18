"""A* pathfinding with a heuristic (optimal for unit step costs)."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (SearchResult, Coord, iter_neighbors, path_to_list,
                               prepare_search, reconstruct_path)


class AStarSolver:
    """Finds an optimal shortest path using A* with a priority queue.

    heuristic: "manhattan" (default) or "euclidean". Both are admissible and
    consistent for 4-connected unit-cost grids, so the returned path is optimal.
    """

    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in self.HEURISTICS:
            raise ValueError(f"heuristic must be one of {self.HEURISTICS}, got {heuristic!r}")
        self.heuristic = heuristic
        self.priority_queue: List[Tuple] = []

    def _h(self, node: Coord, goal: Coord) -> float:
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic == "manhattan":
            return float(d_row + d_col)
        return math.hypot(d_row, d_col)

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        rows, cols = maze_matrix.shape
        grid = (np.asarray(maze_matrix) == 0).tolist()
        counter = itertools.count()
        g_score: Dict[Coord, int] = {start: 0}
        parents: Dict[Coord, Optional[Coord]] = {start: None}
        closed = set()
        explored = 0
        found = False

        t0 = time.perf_counter()
        h_start = self._h(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g_next = g_score[node] + 1
            for n_row, n_col in iter_neighbors(node, rows, cols):
                nb = (n_row, n_col)
                if not grid[n_row][n_col] or nb in closed:
                    continue
                if g_next < g_score.get(nb, math.inf):
                    g_score[nb] = g_next
                    parents[nb] = node
                    h_val = self._h(nb, end)
                    heapq.heappush(self.priority_queue,
                                   (g_next + h_val, h_val, next(counter), nb))
        elapsed = time.perf_counter() - t0

        if not found:
            return SearchResult(nodes_explored=explored, search_time=elapsed,
                                found=False, error="no path from start to end")
        path = reconstruct_path(parents, end)
        return SearchResult(path=path_to_list(path), nodes_explored=explored,
                            search_time=elapsed, path_length=len(path) - 1, found=True)
