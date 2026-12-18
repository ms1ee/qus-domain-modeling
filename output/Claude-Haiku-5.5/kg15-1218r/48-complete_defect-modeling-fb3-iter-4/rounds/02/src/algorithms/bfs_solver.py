"""Breadth-first-search path finding that guarantees the shortest path."""

import time
from collections import deque

import numpy as np

from grid_utils import (
    build_result,
    error_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds a shortest path with breadth-first search.

    visited_matrix: boolean matrix of nodes already discovered
    queue:          FIFO queue (deque) of nodes awaiting expansion
    """

    algorithm_name = "bfs"

    def __init__(self):
        self.visited_matrix = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path, explored_nodes_count,
        path_length, search_time (and error when inputs are invalid)."""
        t0 = time.perf_counter()
        try:
            open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return error_result(str(exc))

        self.visited_matrix = np.zeros(open_mask.shape, dtype=bool)
        self.visited_matrix[start] = True
        self.queue = deque([start])
        parents = {start: None}
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_mask, node):
                if not self.visited_matrix[nb]:
                    self.visited_matrix[nb] = True
                    parents[nb] = node
                    self.queue.append(nb)

        path = reconstruct_path(parents, end) if found else []
        return build_result(path, explored, t0)
