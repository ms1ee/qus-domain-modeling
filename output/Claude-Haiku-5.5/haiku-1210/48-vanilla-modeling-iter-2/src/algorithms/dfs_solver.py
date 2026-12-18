"""Depth-first search path solver using an explicit stack."""

import time
from typing import List

import numpy as np

from algorithms.common import (
    SearchResult,
    build_result,
    iter_open_neighbors,
    prepare_search,
)


class DFSSolver:
    """Finds a path with stack-based depth-first search and backtracking."""

    algorithm_name = "dfs"

    def __init__(self) -> None:
        self.stack: List[tuple] = []
        self.visited: np.ndarray = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        self.visited = np.zeros(maze.shape, dtype=np.uint8)
        parent = {}
        self.stack = [start]
        self.visited[start] = 1
        explored = 0
        found = False

        t0 = time.perf_counter()
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_open_neighbors(maze, node):
                if not self.visited[nb]:
                    self.visited[nb] = 1
                    parent[nb] = node
                    self.stack.append(nb)
        elapsed = time.perf_counter() - t0
        return build_result(found, parent, start, end, explored, elapsed)
