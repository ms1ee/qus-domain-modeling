"""A* pathfinding with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.base import PathSolver, reconstruct_path, visit_matrix
from algorithms.common import Coord, open_neighbors


class AStarSolver(PathSolver):
    """Heuristic best-first search returning an optimal shortest path.

    Attributes:
        heuristic: name of the heuristic used ("manhattan").
        priority_queue: the open-set heap at the end of the last search.
        visit_status: uint8 matrix of expanded (closed) nodes from the last search.
    """

    name = "astar"

    def __init__(self) -> None:
        super().__init__()
        self.heuristic = "manhattan"
        self.priority_queue: List[tuple] = []
        self.visit_status: Optional[np.ndarray] = None

    @staticmethod
    def _h(a: Coord, b: Coord) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def _search(self, grid: List[List[int]], start: Coord,
                end: Coord) -> Tuple[Optional[List[Coord]], int]:
        n_rows, n_cols = len(grid), len(grid[0])
        g_cost: Dict[Coord, int] = {start: 0}
        parent: Dict[Coord, Coord] = {}
        closed = [[False] * n_cols for _ in range(n_rows)]
        counter = itertools.count()
        h_start = self._h(start, end)
        heap: List[tuple] = [(h_start, h_start, next(counter), start)]
        self.priority_queue = heap
        explored = 0

        while heap:
            _, _, _, current = heapq.heappop(heap)
            if closed[current[0]][current[1]]:
                continue
            closed[current[0]][current[1]] = True
            explored += 1
            if current == end:
                self.visit_status = visit_matrix(closed)
                return reconstruct_path(parent, start, end), explored
            for nb in open_neighbors(grid, current[0], current[1]):
                if closed[nb[0]][nb[1]]:
                    continue
                tentative = g_cost[current] + 1
                if nb not in g_cost or tentative < g_cost[nb]:
                    g_cost[nb] = tentative
                    parent[nb] = current
                    h_nb = self._h(nb, end)
                    heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

        self.visit_status = visit_matrix(closed)
        return None, explored
