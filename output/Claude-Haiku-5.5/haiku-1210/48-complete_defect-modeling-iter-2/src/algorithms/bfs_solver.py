"""Breadth-first search path solver (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.search_utils import (
    build_result,
    failure_result,
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds the shortest path using a FIFO queue.

    Attributes:
        name: algorithm name.
        visited: boolean matrix of discovered cells from the last solve call.
    """

    def __init__(self):
        self.name = "BFS"
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path, explored_nodes_count,
        path_length, search_time and error."""
        maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return failure_result(self.name, error)

        open_mask = (maze == 0).tolist()
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        visited[start] = True
        parents = {start: None}
        queue = deque([start])
        explored = 0
        found = False

        began = time.perf_counter()
        while queue:
            current = queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in iter_open_neighbors(open_mask, current):
                if not visited[neighbor]:
                    visited[neighbor] = True
                    parents[neighbor] = current
                    queue.append(neighbor)
        elapsed = time.perf_counter() - began

        self.visited = visited
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.name, path, explored, elapsed)
