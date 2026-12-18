"""A* pathfinding with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict

import numpy as np

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def manhattan_distance(a: tuple, b: tuple) -> int:
    """Manhattan distance between two [row, column] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Find an optimal shortest path guided by an admissible heuristic."""

    algorithm_name = "astar"
    heuristic_function = "manhattan"

    def __init__(self) -> None:
        self.priority_queue: list = []
        self.visited_matrix: np.ndarray | None = None

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search from start to end and return a standard result dictionary."""
        walls, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        counter = itertools.count()
        g_score: Dict[tuple, int] = {start: 0}
        parents: Dict[tuple, Any] = {start: None}
        closed = np.zeros(walls.shape, dtype=bool)
        visited = np.zeros(walls.shape, dtype=bool)
        visited[start] = True

        h_start = manhattan_distance(start, end)
        heap: list = [(h_start, h_start, next(counter), start)]
        self.priority_queue = heap
        explored = 0
        found = False

        while heap:
            _f, _h, _c, node = heapq.heappop(heap)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for neighbour in open_neighbors(walls, node[0], node[1]):
                if closed[neighbour]:
                    continue
                tentative = g_node + 1
                if tentative < g_score.get(neighbour, float("inf")):
                    g_score[neighbour] = tentative
                    parents[neighbour] = node
                    visited[neighbour] = True
                    h_val = manhattan_distance(neighbour, end)
                    heapq.heappush(heap, (tentative + h_val, h_val, next(counter), neighbour))

        elapsed = time.perf_counter() - began
        self.visited_matrix = visited
        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, explored, elapsed)
