"""Depth-first search path finding."""

import time

import numpy as np

from algorithms.base import build_result, iter_open_neighbors, prepare_search, reconstruct_path


class DFSSolver:
    """Finds a path with stack-based depth-first search.

    Attributes:
        stack (list): the DFS stack of coordinates (last search state).
    """

    def __init__(self):
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path.

        Returns:
            dict: found_solution, path ([row, col] list), explored_nodes_count,
                  path_length (number of cells on the path), search_time (seconds).
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        visited = np.zeros(grid.shape, dtype=bool)
        parents = {start: None}
        self.stack = [start]
        visited[start] = True
        explored = 0
        found = False

        began = time.perf_counter()
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in iter_open_neighbors(grid, node[0], node[1]):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    parents[neighbour] = node
                    self.stack.append(neighbour)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, start, end) if found else []
        return build_result(path, explored, elapsed)
