"""Breadth-first search path finding (shortest path on unit-cost grids)."""

import time
from collections import deque

import numpy as np

from maze_utils import OPEN, neighbors, prepare_search, reconstruct_path, search_result


class BFSSolver:
    """Queue-based breadth-first search.

    Attributes:
        queue: collections.deque of frontier nodes.
        visited: boolean matrix of discovered nodes.
    """

    ALGORITHM = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Find a shortest path from start to end.

        Returns:
            dict with keys found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm and error.
        """
        arr, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error:
            return search_result(self.ALGORITHM, False, [], 0, 0.0, error)

        t0 = time.perf_counter()
        rows, cols = arr.shape
        self.visited = np.zeros(arr.shape, dtype=bool)
        self.visited[start] = True
        self.queue = deque([start])
        parent = {start: None}
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(node, rows, cols):
                if arr[nb] == OPEN and not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = node
                    self.queue.append(nb)

        path = reconstruct_path(parent, end) if found else []
        elapsed = time.perf_counter() - t0
        return search_result(self.ALGORITHM, found, path, explored, elapsed)
