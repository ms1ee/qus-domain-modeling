"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque
from typing import Any

import numpy as np

from .common import SearchResult, open_neighbors, prepare_search, reconstruct_path


class BFSSolver:
    """Find the shortest path using a FIFO queue."""

    name = "bfs"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        matrix, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        rows, cols = matrix.shape
        grid = matrix.tolist()
        visited = np.zeros((rows, cols), dtype=bool)
        came_from = {start: None}
        visited[start[0], start[1]] = True
        queue = deque([start])
        explored = 0
        found = False

        t0 = time.perf_counter()
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            r, c = node
            for nb in open_neighbors(grid, rows, cols, r, c):
                if not visited[nb[0], nb[1]]:
                    visited[nb[0], nb[1]] = True
                    came_from[nb] = node
                    queue.append(nb)
        elapsed = time.perf_counter() - t0

        path = reconstruct_path(came_from, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            found_solution=found,
        )
