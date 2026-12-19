"""A* pathfinding with Manhattan or Euclidean heuristics."""
from __future__ import annotations

import heapq
import math
from time import perf_counter
from typing import Dict, List, Optional, Tuple

from .common import SearchResult, grid_neighbors, prepare_search, reconstruct_path

HEURISTIC_TYPES = ("manhattan", "euclidean")


class AStarSolver:
    """Finds an optimal shortest path using A* search.

    Attributes:
        open_set: the binary heap of frontier entries (f, h, counter, node).
        g_scores: best known cost from the start to each node.
        heuristic_type: "manhattan" or "euclidean".
    """

    def __init__(self, heuristic_type: str = "manhattan") -> None:
        if not isinstance(heuristic_type, str) or heuristic_type.lower() not in HEURISTIC_TYPES:
            raise ValueError(
                f"unknown heuristic {heuristic_type!r}; choose one of {HEURISTIC_TYPES}"
            )
        self.heuristic_type = heuristic_type.lower()
        self.open_set: List[tuple] = []
        self.g_scores: Dict[Tuple[int, int], int] = {}

    def heuristic(self, node: Tuple[int, int], goal: Tuple[int, int]) -> float:
        """Estimate remaining cost from node to goal (admissible for unit steps)."""
        dr = abs(node[0] - goal[0])
        dc = abs(node[1] - goal[1])
        if self.heuristic_type == "euclidean":
            return math.hypot(dr, dc)
        return float(dr + dc)

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for an optimal path from start_point to end_point."""
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)

        t0 = perf_counter()
        h0 = self.heuristic(start, end)
        self.open_set = [(h0, h0, 0, start)]
        self.g_scores = {start: 0}
        parent: Dict[Tuple[int, int], Optional[Tuple[int, int]]] = {start: None}
        closed = set()
        counter = 0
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
            g_node = self.g_scores[node]
            for nb in grid_neighbors(grid, node):
                if nb in closed:
                    continue
                tentative = g_node + 1
                if nb not in self.g_scores or tentative < self.g_scores[nb]:
                    self.g_scores[nb] = tentative
                    parent[nb] = node
                    h = self.heuristic(nb, end)
                    counter += 1
                    heapq.heappush(self.open_set, (tentative + h, h, counter, nb))
        elapsed = perf_counter() - t0

        if not found:
            return SearchResult([], explored, elapsed, 0)
        path = reconstruct_path(parent, end)
        return SearchResult(path, explored, elapsed, len(path) - 1)
