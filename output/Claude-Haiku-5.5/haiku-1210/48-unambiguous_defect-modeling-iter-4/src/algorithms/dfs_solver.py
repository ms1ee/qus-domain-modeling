"""Depth-first search pathfinding using an explicit stack."""

import time

import numpy as np

from grid_utils import SearchResult, make_result, neighbors, validate_search_inputs


class DFSSolver:
    """Finds a path with depth-first search. Fast and memory-light, not shortest."""

    def __init__(self):
        self.visit_status = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            SearchResult with path, nodes explored, search time and path length.
        """
        start, end, error = validate_search_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(path=[], nodes_explored=0, search_time=0.0,
                                path_length=0, found=False, error=error)
        t0 = time.perf_counter()
        rows, cols = maze_matrix.shape
        self.visit_status = np.zeros((rows, cols), dtype=np.uint8)
        self.visit_status[start] = 1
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
            for nb in neighbors(maze_matrix, node[0], node[1]):
                if not self.visit_status[nb]:
                    self.visit_status[nb] = 1
                    parents[nb] = node
                    self.stack.append(nb)
        return make_result(found, parents, end, explored, t0)
