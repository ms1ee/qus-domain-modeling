"""A* pathfinder with Manhattan heuristic (optimal on 4-connected grids)."""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict, List, Tuple

import numpy as np

from maze_common import Coord, neighbors, prepare_search, reconstruct_path
from models import SearchResult


class AStarSolver:
    """Heuristic search using f = g + h, with h = Manhattan distance.

    Manhattan distance is admissible and consistent for 4-connected unit-cost grids,
    so the first path found to the goal is optimal.
    """

    def __init__(self) -> None:
        self.open_set: List[Tuple[float, float, int, Coord]] = []
        self.g_scores: np.ndarray = np.empty((0, 0))
        self.heuristic: str = "manhattan"

    @staticmethod
    def heuristic_function(node: Coord, goal: Coord) -> float:
        """Manhattan distance heuristic h(node, goal)."""
        return float(abs(node[0] - goal[0]) + abs(node[1] - goal[1]))

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Search from start to end. Raises ValueError on invalid input."""
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)

        began = time.perf_counter()
        g = np.full(grid.shape, np.inf, dtype=float)
        g[start] = 0.0
        self.g_scores = g
        closed = np.zeros(grid.shape, dtype=bool)
        came_from: Dict[Coord, Coord] = {}
        counter = itertools.count()

        h_start = self.heuristic_function(start, end)
        open_set: List[Tuple[float, float, int, Coord]] = [(h_start, h_start, next(counter), start)]
        self.open_set = open_set

        explored = 0
        found = False
        while open_set:
            _f, _h, _tie, node = heapq.heappop(open_set)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(grid, node):
                tentative = g[node] + 1.0
                if tentative < g[nb]:
                    g[nb] = tentative
                    came_from[nb] = node
                    h_nb = self.heuristic_function(nb, end)
                    heapq.heappush(open_set, (tentative + h_nb, h_nb, next(counter), nb))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(came_from, start, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=float(elapsed),
            path_length=len(path),
            found=found,
        )
