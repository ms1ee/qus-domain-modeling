"""Depth-first search pathfinder."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from .common import SearchResult, open_neighbors, prepare_search, reconstruct_path


class DFSSolver:
    """Find a path with an explicit stack based depth-first search."""

    name = "dfs"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        matrix, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        rows, cols = matrix.shape
        grid = matrix.tolist()
        visited = np.zeros((rows, cols), dtype=bool)
        came_from = {}
        stack = [(start, None)]  # (node, parent)
        explored = 0
        found = False

        t0 = time.perf_counter()
        while stack:
            node, parent = stack.pop()
            r, c = node
            if visited[r, c]:
                continue
            visited[r, c] = True
            came_from[node] = parent
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(grid, rows, cols, r, c):
                if not visited[nb[0], nb[1]]:
                    stack.append((nb, node))
        elapsed = time.perf_counter() - t0

        path = reconstruct_path(came_from, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            found_solution=found,
        )
