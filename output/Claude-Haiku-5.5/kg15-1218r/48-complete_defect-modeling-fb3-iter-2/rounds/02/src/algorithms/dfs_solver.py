"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.search_utils import (
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Stack-based depth-first search with parent tracking for path recovery."""

    ALGORITHM_NAME = "dfs"

    def __init__(self):
        self.stack = []
        self.visit_status = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path. Returns a standard result dictionary."""
        began = time.perf_counter()
        try:
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return make_result(self.ALGORITHM_NAME, False, [], 0,
                               time.perf_counter() - began, str(exc))

        walkable = grid == 0
        self.visit_status = np.zeros(grid.shape, dtype=bool)
        parents = {start: None}
        self.stack = [start]
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            if self.visit_status[node]:
                continue
            self.visit_status[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(walkable, node):
                if not self.visit_status[neighbor]:
                    if neighbor not in parents:
                        parents[neighbor] = node
                    self.stack.append(neighbor)

        path = reconstruct_path(parents, end) if found else []
        return make_result(self.ALGORITHM_NAME, found, path, explored,
                           time.perf_counter() - began)
