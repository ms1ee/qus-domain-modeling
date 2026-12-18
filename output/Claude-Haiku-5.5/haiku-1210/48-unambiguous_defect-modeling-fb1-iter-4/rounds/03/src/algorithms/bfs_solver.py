"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque

import numpy as np

from algorithms.common import (
    SearchResult,
    failure_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds a shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self) -> None:
        self.queue: deque = deque()
        self.visited: np.ndarray | None = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        grid, start, end, errors = prepare_search(maze_matrix, start_point, end_point)
        if errors:
            return failure_result("; ".join(errors))

        started = time.perf_counter()
        visited = np.zeros(grid.shape, dtype=bool)
        visited[start] = True
        parent: dict = {}
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(grid, node):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    parent[neighbour] = node
                    self.queue.append(neighbour)

        elapsed = time.perf_counter() - started
        self.visited = visited
        if not found:
            return failure_result("No path found from start to end", explored, elapsed)

        path = reconstruct_path(parent, start, end)
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=True,
        )
