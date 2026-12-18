"""Breadth-first search pathfinding (shortest path on unit-cost grids)."""

from collections import deque
import time

import numpy as np

from algorithms.common import (OPEN, failure_result, iter_neighbors, make_result,
                               prepare_search, reconstruct_path)


class BFSSolver:
    """Find the shortest path with a queue based breadth-first search.

    Attributes:
        queue: the search queue (last state after solve).
        visited: boolean visit map (last state after solve).
    """

    name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path.

        Returns:
            dict with found_solution, path, explored_nodes_count,
            search_time, path_length, error.
        """
        arr, start, end, err = prepare_search(maze_matrix, start_point, end_point)
        if err:
            return failure_result(err)

        t0 = time.perf_counter()
        visited = np.zeros(arr.shape, dtype=bool)
        parent = {start: None}
        visited[start] = True
        self.visited = visited
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_neighbors(node, arr.shape):
                if arr[nb] == OPEN and not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    self.queue.append(nb)

        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
