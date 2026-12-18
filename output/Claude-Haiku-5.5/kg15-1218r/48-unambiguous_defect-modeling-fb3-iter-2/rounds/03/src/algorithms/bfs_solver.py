"""Breadth-first search pathfinding; guarantees the shortest path."""

import time
from collections import deque

import numpy as np

from algorithms.common import (
    make_error_result,
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds a shortest path with queue-based breadth-first search."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return make_error_result(self.name, error)

        began = time.perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        visited[start] = True
        parent = {}
        queue = deque([start])
        explored = 0
        found = False

        while queue:
            current = queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    parent[neighbour] = current
                    queue.append(neighbour)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return make_result(self.name, path, explored, elapsed, found, visited)
