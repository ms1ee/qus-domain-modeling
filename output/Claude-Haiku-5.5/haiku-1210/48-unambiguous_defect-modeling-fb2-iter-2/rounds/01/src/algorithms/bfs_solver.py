"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms._common import (
    check_endpoints,
    free_mask,
    free_neighbors,
    make_result,
    reconstruct_path,
    validate_grid,
)


class BFSSolver:
    """Queue-based breadth-first search that guarantees the shortest path.

    path_length is the number of coordinates in the returned path.
    """

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        grid = validate_grid(maze_matrix)
        start, end = check_endpoints(grid, start_point, end_point)
        free = free_mask(grid)
        visited = np.zeros(grid.shape, dtype=bool)
        visited[start[0], start[1]] = True
        parent = {start: None}
        explored = 0
        found = False

        self.queue = deque([start])
        t0 = time.perf_counter()
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in free_neighbors(free, node):
                if not visited[nb[0], nb[1]]:
                    visited[nb[0], nb[1]] = True
                    parent[nb] = node
                    self.queue.append(nb)
        elapsed = time.perf_counter() - t0

        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed, visited)
