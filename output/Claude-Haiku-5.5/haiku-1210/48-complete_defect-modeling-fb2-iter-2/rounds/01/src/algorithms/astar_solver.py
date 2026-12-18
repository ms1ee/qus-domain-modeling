"""A* pathfinding with a priority queue and admissible heuristics."""

import heapq
import itertools
import math
import time

import numpy as np

from algorithms.base_solver import (
    SearchResult,
    reconstruct_path,
    to_coordinate_list,
    validate_search_inputs,
)
from maze_validator import iter_open_neighbors

HEURISTIC_TYPES = ("manhattan", "euclidean")


class AStarSolver:
    """Finds an optimal path using f = g + h with a binary heap.

    Attributes:
        heuristic_type: "manhattan" (default) or "euclidean".
        priority_queue: heap of (f_score, tie_breaker, coordinate).
    """

    def __init__(self, heuristic_type: str = "manhattan"):
        if heuristic_type not in HEURISTIC_TYPES:
            raise ValueError(
                f"unsupported heuristic '{heuristic_type}'; choose from {', '.join(HEURISTIC_TYPES)}"
            )
        self.heuristic_type = heuristic_type
        self.priority_queue = []
        self.visited = None

    def _heuristic(self, node, goal) -> float:
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic_type == "euclidean":
            return math.hypot(d_row, d_col)
        return float(d_row + d_col)

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        rows, cols = grid.shape
        self.visited = np.zeros((rows, cols), dtype=bool)
        counter = itertools.count()
        g_cost = {start: 0}
        parents = {start: None}
        self.priority_queue = [(self._heuristic(start, end), next(counter), start)]
        explored = 0
        found = False

        began = time.perf_counter()
        while self.priority_queue:
            _, _, node = heapq.heappop(self.priority_queue)
            if self.visited[node]:
                continue
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_open_neighbors(grid, node[0], node[1]):
                if self.visited[neighbor]:
                    continue
                tentative = g_cost[node] + 1
                if neighbor not in g_cost or tentative < g_cost[neighbor]:
                    g_cost[neighbor] = tentative
                    parents[neighbor] = node
                    f_score = tentative + self._heuristic(neighbor, end)
                    heapq.heappush(self.priority_queue, (f_score, next(counter), neighbor))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, end) if found else []
        return SearchResult(
            path=to_coordinate_list(path),
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
