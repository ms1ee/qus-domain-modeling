"""Depth-first search path finding with an explicit stack."""

from time import perf_counter

import numpy as np

from .common import make_search_result, passable_neighbors, prepare_search_inputs, reconstruct_path


class DFSSolver:
    """Finds a path by depth-first search with stack-based backtracking."""

    algorithm_name = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with path, nodes_explored, search_time, path_length, found."""
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        began = perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        visited[start] = True
        parents = {start: None}
        self.stack = [start]
        explored = 0
        found = False
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in passable_neighbors(maze, node):
                if not visited[nb]:
                    visited[nb] = True
                    parents[nb] = node
                    self.stack.append(nb)
        elapsed = perf_counter() - began
        self.visited = visited
        path = reconstruct_path(parents, end) if found else []
        return make_search_result(path, explored, elapsed)
