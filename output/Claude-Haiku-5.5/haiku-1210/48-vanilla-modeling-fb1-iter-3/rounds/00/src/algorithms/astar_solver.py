"""A* pathfinding with Manhattan or Euclidean heuristics."""

from __future__ import annotations

import heapq
import itertools
import math

import numpy as np

from algorithms.base import BaseSolver, open_neighbors, reconstruct_path


class AStarSolver(BaseSolver):
    """Best-first search using f = g + h. Returns an optimal path.

    Args:
        heuristic: "manhattan" (default) or "euclidean". Both are admissible
            and consistent for unit-cost grid moves, so the path is optimal.
    """

    algorithm_name = "astar"
    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic="manhattan"):
        super().__init__()
        if heuristic not in self.HEURISTICS:
            raise ValueError(f"unsupported heuristic {heuristic!r}; use one of {self.HEURISTICS}")
        self.heuristic = heuristic
        self.priority_queue = []

    def _h(self, node, goal):
        dr = abs(node[0] - goal[0])
        dc = abs(node[1] - goal[1])
        if self.heuristic == "manhattan":
            return dr + dc
        return math.hypot(dr, dc)

    def _search(self, grid, rows, cols, start, end):
        self.visit_status = np.zeros((rows, cols), dtype=bool)
        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        self.priority_queue = [(self._h(start, end), next(counter), 0, start)]
        explored = 0
        while self.priority_queue:
            _, _, g, node = heapq.heappop(self.priority_queue)
            r, c = node
            if self.visit_status[r, c]:
                continue
            self.visit_status[r, c] = True
            explored += 1
            if node == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(grid, rows, cols, r, c):
                if self.visit_status[nb[0], nb[1]]:
                    continue
                ng = g + 1
                if ng < g_score.get(nb, math.inf):
                    g_score[nb] = ng
                    parent[nb] = node
                    heapq.heappush(
                        self.priority_queue,
                        (ng + self._h(nb, end), next(counter), ng, nb),
                    )
        return None, explored
