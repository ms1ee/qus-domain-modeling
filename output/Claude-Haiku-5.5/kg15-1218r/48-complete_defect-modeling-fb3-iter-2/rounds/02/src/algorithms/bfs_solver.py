"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.search_utils import (
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Queue-based breadth-first search that guarantees the shortest path."""

    ALGORITHM_NAME = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visit_status = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path. Returns a standard result dictionary."""
        began = time.perf_counter()
        try:
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return make_result(self.ALGORITHM_NAME, False, [], 0,
                               time.perf_counter() - began, str(exc))

        walkable = grid == 0
        self.visit_status = np.zeros(grid.shape, dtype=bool)
        parents = {start: None}
        self.visit_status[start] = True
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(walkable, node):
                if not self.visit_status[neighbor]:
                    self.visit_status[neighbor] = True
                    parents[neighbor] = node
                    self.queue.append(neighbor)

        path = reconstruct_path(parents, end) if found else []
        return make_result(self.ALGORITHM_NAME, found, path, explored,
                           time.perf_counter() - began)
