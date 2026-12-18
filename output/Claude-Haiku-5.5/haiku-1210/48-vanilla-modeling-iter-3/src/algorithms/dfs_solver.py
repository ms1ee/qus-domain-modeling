"""Depth-first search pathfinding with explicit stack and parent tracking."""

import time

import numpy as np

from algorithms.common import PathResult, open_neighbors, prepare_search, reconstruct_path


class DFSSolver:
    """Finds a path with stack-based depth-first search."""

    name = "dfs"

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        try:
            open_grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return PathResult(error=str(exc))

        rows, cols = open_grid.shape
        began = time.perf_counter()
        visited = np.zeros((rows, cols), dtype=bool)
        parent = {start: None}
        stack = [start]
        visited[start] = True
        explored = 0
        found = False

        while stack:
            current = stack.pop()
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(open_grid, current):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = current
                    stack.append(nb)

        elapsed = time.perf_counter() - began
        if not found:
            return PathResult(found=False, nodes_explored=explored, search_time=elapsed)

        path = reconstruct_path(parent, end)
        return PathResult(
            found=True,
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
        )
