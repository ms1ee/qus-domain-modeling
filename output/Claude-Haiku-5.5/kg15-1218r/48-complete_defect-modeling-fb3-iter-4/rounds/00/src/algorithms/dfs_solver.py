"""Depth-first-search path finding with an explicit stack and backtracking."""

import time

import numpy as np

from grid_utils import (
    build_result,
    error_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path with depth-first search.

    visited_matrix: boolean matrix of nodes already expanded
    stack:          list of (node, parent) entries awaiting expansion
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.visited_matrix = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path, explored_nodes_count,
        path_length, search_time (and error when inputs are invalid)."""
        t0 = time.perf_counter()
        try:
            open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return error_result(str(exc))

        self.visited_matrix = np.zeros(open_mask.shape, dtype=bool)
        self.stack = [(start, None)]
        parents = {}
        explored = 0
        found = False

        while self.stack:
            node, parent = self.stack.pop()
            if self.visited_matrix[node]:
                continue
            self.visited_matrix[node] = True
            parents[node] = parent
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_mask, node):
                if not self.visited_matrix[nb]:
                    self.stack.append((nb, node))

        path = reconstruct_path(parents, end) if found else []
        return build_result(path, explored, t0)
