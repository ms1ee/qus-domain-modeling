"""A* pathfinding with a Manhattan distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import time
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import (
    SolveResult,
    open_neighbors,
    prepare_search,
    reconstruct_path,
    to_coordinate_list,
)


class AStarSolver:
    """Find an optimal path using A* with the Manhattan heuristic.

    The Manhattan distance is admissible and consistent for unit-cost 4-connected
    grids, so the first time the goal is popped the path is optimal.

    Attributes:
        algorithm_name: Identifier "astar".
        heuristic: Name of the heuristic in use ("manhattan").
        priority_queue: Heap of (f, h, counter, node) entries of the last search.
    """

    algorithm_name = "astar"
    heuristic = "manhattan"

    def __init__(self) -> None:
        self.priority_queue: List[Tuple[int, int, int, Tuple[int, int]]] = []

    @staticmethod
    def heuristic_value(node: Tuple[int, int], goal: Tuple[int, int]) -> int:
        """Manhattan distance between node and goal."""
        return abs(node[0] - goal[0]) + abs(node[1] - goal[1])

    def solve(self, maze_matrix, start_point, end_point) -> SolveResult:
        """Search for an optimal path from start_point to end_point.

        Raises:
            ValueError: If the maze or the points are invalid.
        """
        mask, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)

        began = time.perf_counter()
        closed = np.zeros((rows, cols), dtype=bool)
        g_score = {start: 0}
        parent = {}
        counter = itertools.count()
        self.priority_queue = [
            (self.heuristic_value(start, end), self.heuristic_value(start, end), next(counter), start)
        ]

        explored = 0
        found = False
        while self.priority_queue:
            _f, _h, _tie, node = heapq.heappop(self.priority_queue)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break

            g_node = g_score[node]
            for nb in open_neighbors(mask, node[0], node[1]):
                if closed[nb]:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative
                    parent[nb] = node
                    h = self.heuristic_value(nb, end)
                    heapq.heappush(self.priority_queue, (tentative + h, h, next(counter), nb))

        elapsed = time.perf_counter() - began
        if not found:
            return SolveResult([], explored, elapsed, 0, False)

        path = reconstruct_path(parent, start, end)
        return SolveResult(to_coordinate_list(path), explored, elapsed, len(path), True)
