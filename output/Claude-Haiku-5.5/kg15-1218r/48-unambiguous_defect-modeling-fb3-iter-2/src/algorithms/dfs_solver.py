"""Depth-first search pathfinding using an explicit stack."""

import time

import numpy as np

from algorithms.common import (
    make_error_result,
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path with stack-based depth-first search."""

    name = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return make_error_result(self.name, error)

        began = time.perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        stack = [start]
        explored = 0
        found = False

        while stack:
            current = stack.pop()
            if visited[current]:
                continue
            visited[current] = True
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if not visited[neighbour]:
                    parent[neighbour] = current
                    stack.append(neighbour)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return make_result(self.name, path, explored, elapsed, found, visited)
