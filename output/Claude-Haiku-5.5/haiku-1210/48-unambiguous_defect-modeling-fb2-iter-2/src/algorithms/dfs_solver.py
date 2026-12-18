"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms._common import (
    check_endpoints,
    free_mask,
    free_neighbors,
    make_result,
    reconstruct_path,
    validate_grid,
)


class DFSSolver:
    """Stack-based depth-first search. Finds a valid path, not necessarily the shortest.

    path_length is the number of coordinates in the returned path.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        grid = validate_grid(maze_matrix)
        start, end = check_endpoints(grid, start_point, end_point)
        free = free_mask(grid)
        visited = np.zeros(grid.shape, dtype=bool)
        parent = {}
        explored = 0
        found = False

        self.stack = [(start, None)]
        t0 = time.perf_counter()
        while self.stack:
            node, par = self.stack.pop()
            if visited[node[0], node[1]]:
                continue
            visited[node[0], node[1]] = True
            parent[node] = par
            explored += 1
            if node == end:
                found = True
                break
            for nb in free_neighbors(free, node):
                if not visited[nb[0], nb[1]]:
                    self.stack.append((nb, node))
        elapsed = time.perf_counter() - t0

        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed, visited)
