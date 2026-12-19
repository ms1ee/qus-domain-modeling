"""Breadth-first search path finding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.base import build_result, iter_open_neighbors, prepare_search, reconstruct_path


class BFSSolver:
    """Finds a shortest path with queue-based breadth-first search.

    Attributes:
        queue (collections.deque): the BFS frontier (last search state).
    """

    def __init__(self):
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a shortest path.

        Returns:
            dict: found_solution, path ([row, col] list), explored_nodes_count,
                  path_length (number of cells on the path), search_time (seconds).
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        visited = np.zeros(grid.shape, dtype=bool)
        parents = {start: None}
        self.queue = deque([start])
        visited[start] = True
        explored = 0
        found = False

        began = time.perf_counter()
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in iter_open_neighbors(grid, node[0], node[1]):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    parents[neighbour] = node
                    self.queue.append(neighbour)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, start, end) if found else []
        return build_result(path, explored, elapsed)
