"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.common import (OPEN, failure_result, iter_neighbors, make_result,
                               prepare_search, reconstruct_path)


class DFSSolver:
    """Find a path with an explicit stack based depth-first search.

    Attributes:
        stack: the search stack (last state after solve).
        visited: boolean visit map (last state after solve).
    """

    name = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path.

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
        self.visited = visited
        self.stack = [start]
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            if visited[node]:
                continue
            visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_neighbors(node, arr.shape):
                if arr[nb] == OPEN and not visited[nb] and nb not in parent:
                    parent[nb] = node
                    self.stack.append(nb)

        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
