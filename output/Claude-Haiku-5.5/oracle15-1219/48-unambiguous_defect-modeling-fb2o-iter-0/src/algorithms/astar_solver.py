"""A* pathfinder with Manhattan or Euclidean heuristic."""

from __future__ import annotations

import heapq
import math
import time
from typing import Any, Dict, Optional, Set, Tuple

from .common import Point, SearchResult, open_neighbors, prepare_search, reconstruct_path


class AStarSolver:
    """Find an optimal path using a priority queue guided by a heuristic."""

    name = "astar"
    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in self.HEURISTICS:
            raise ValueError(
                f"unsupported heuristic {heuristic!r}; choose from {', '.join(self.HEURISTICS)}"
            )
        self.heuristic = heuristic

    def _h(self, a: Point, b: Point) -> float:
        dr = abs(a[0] - b[0])
        dc = abs(a[1] - b[1])
        if self.heuristic == "euclidean":
            return math.hypot(dr, dc)
        return float(dr + dc)

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        matrix, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        rows, cols = matrix.shape
        grid = matrix.tolist()
        g_score: Dict[Point, int] = {start: 0}
        came_from: Dict[Point, Optional[Point]] = {start: None}
        closed: Set[Point] = set()
        open_heap = []
        counter = 0
        h0 = self._h(start, end)
        heapq.heappush(open_heap, (h0, h0, counter, start))
        explored = 0
        found = False

        t0 = time.perf_counter()
        while open_heap:
            _f, _h, _tie, node = heapq.heappop(open_heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g = g_score[node]
            r, c = node
            for nb in open_neighbors(grid, rows, cols, r, c):
                if nb in closed:
                    continue
                tentative = g + 1
                if tentative < g_score.get(nb, math.inf):
                    g_score[nb] = tentative
                    came_from[nb] = node
                    hv = self._h(nb, end)
                    counter += 1
                    heapq.heappush(open_heap, (tentative + hv, hv, counter, nb))
        elapsed = time.perf_counter() - t0

        path = reconstruct_path(came_from, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            found_solution=found,
        )
