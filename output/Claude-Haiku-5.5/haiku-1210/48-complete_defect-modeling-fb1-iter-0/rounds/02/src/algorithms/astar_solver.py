"""A* pathfinder with Manhattan or Euclidean heuristic."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Any, Dict, List, Set, Tuple

from algorithms._common import SearchResult, make_result, neighbors, prepare_search

HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Heuristic best-first search with optimal results on unit-cost grids.

    Attributes:
        open_set: Priority queue of (f, h, tie, node) tuples.
        heuristic: Name of the heuristic in use.
    """

    name = "astar"

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in HEURISTICS:
            raise ValueError(f"unsupported heuristic '{heuristic}'; choose from {', '.join(HEURISTICS)}")
        self.heuristic = heuristic
        self.open_set: List[Tuple[float, float, int, Any]] = []

    def _h(self, node: Tuple[int, int], goal: Tuple[int, int]) -> float:
        dr = abs(node[0] - goal[0])
        dc = abs(node[1] - goal[1])
        if self.heuristic == "manhattan":
            return float(dr + dc)
        return math.hypot(dr, dc)

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Find an optimal path from start to end."""
        t0 = time.perf_counter()
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        g_cost: Dict[Tuple[int, int], int] = {start: 0}
        parent: Dict[Tuple[int, int], Tuple[int, int]] = {}
        closed: Set[Tuple[int, int]] = set()
        counter = itertools.count()
        h0 = self._h(start, end)
        self.open_set = [(h0, h0, next(counter), start)]
        explored = 0
        found = False
        while self.open_set:
            _, _, _, node = heapq.heappop(self.open_set)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_mask, node):
                if nb in closed:
                    continue
                tentative = g_cost[node] + 1
                if tentative < g_cost.get(nb, math.inf):
                    g_cost[nb] = tentative
                    parent[nb] = node
                    h = self._h(nb, end)
                    heapq.heappush(self.open_set, (tentative + h, h, next(counter), nb))
        return make_result(found, parent, start, end, explored, t0)
