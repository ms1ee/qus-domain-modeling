"""A* pathfinder with Manhattan-distance heuristic."""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from algorithms.base import Coord, SearchResult, neighbors, reconstruct_path


class AStarSolver:
    """Finds an optimal shortest path using f = g + h with a priority queue.

    Attributes:
        open_set: binary heap of (f, h, tie_breaker, node) entries.
        g_scores: best known actual cost from the start to each node.
        heuristic: name of the heuristic in use ("manhattan").
    """

    algorithm_name = "astar"

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic != "manhattan":
            raise ValueError(f"unsupported heuristic '{heuristic}'; use 'manhattan'")
        self.heuristic = heuristic
        self.open_set: List[Tuple[int, int, int, Coord]] = []
        self.g_scores: Dict[Coord, int] = {}
        self.visited: Optional[np.ndarray] = None

    @staticmethod
    def _h(a: Coord, b: Coord) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def solve(self, maze_matrix: np.ndarray, start_point: Coord, end_point: Coord) -> SearchResult:
        began = time.perf_counter()
        counter = itertools.count()
        self.visited = np.zeros(maze_matrix.shape, dtype=bool)
        self.g_scores = {start_point: 0}
        came_from: Dict[Coord, Optional[Coord]] = {start_point: None}
        closed: Set[Coord] = set()
        h0 = self._h(start_point, end_point)
        self.open_set = [(h0, h0, next(counter), start_point)]
        explored = 0
        found = False

        while self.open_set:
            _, _, _, current = heapq.heappop(self.open_set)
            if current in closed:
                continue
            closed.add(current)
            self.visited[current] = True
            explored += 1
            if current == end_point:
                found = True
                break
            g_cur = self.g_scores[current]
            for nb in neighbors(maze_matrix, current):
                tentative = g_cur + 1
                if tentative < self.g_scores.get(nb, float("inf")):
                    self.g_scores[nb] = tentative
                    came_from[nb] = current
                    hn = self._h(nb, end_point)
                    heapq.heappush(self.open_set, (tentative + hn, hn, next(counter), nb))

        elapsed = time.perf_counter() - began
        if not found:
            return SearchResult([], explored, elapsed, 0, False)
        path = reconstruct_path(came_from, start_point, end_point)
        return SearchResult(path, explored, elapsed, len(path) - 1, True)
