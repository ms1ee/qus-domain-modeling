"""A* pathfinding with Manhattan-distance heuristic (optimal on grids)."""

from __future__ import annotations

import heapq
import itertools

import numpy as np

from .common import BaseSolver, manhattan, open_neighbors, reconstruct_path


class AStarSolver(BaseSolver):
    """Best-first search ordered by f = g + h.

    priority_queue: binary heap of (f, g, tie_breaker, cell).
    g_scores: best known cost from start to each cell.
    """

    name = "astar"

    def __init__(self) -> None:
        self.priority_queue: list = []
        self.g_scores: np.ndarray | None = None

    def _search(self, arr, start, end):
        self.g_scores = np.full(arr.shape, np.inf)
        self.g_scores[start] = 0.0
        closed = np.zeros(arr.shape, dtype=bool)
        counter = itertools.count()
        self.priority_queue = [(manhattan(start, end), 0, next(counter), start)]
        parent = {start: None}
        explored = 0
        while self.priority_queue:
            _f, g, _tie, current = heapq.heappop(self.priority_queue)
            if closed[current]:
                continue
            closed[current] = True
            explored += 1
            if current == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(arr, current):
                ng = g + 1
                if ng < self.g_scores[nb]:
                    self.g_scores[nb] = ng
                    parent[nb] = current
                    heapq.heappush(
                        self.priority_queue,
                        (ng + manhattan(nb, end), ng, next(counter), nb),
                    )
        return [], explored
