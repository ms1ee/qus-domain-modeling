"""Depth-first search path finding."""

import time

import numpy as np

from maze_utils import OPEN, neighbors, prepare_search, reconstruct_path, search_result


class DFSSolver:
    """Stack-based depth-first search.

    Attributes:
        stack: current DFS stack of nodes.
        visited: boolean matrix of visited nodes.
    """

    ALGORITHM = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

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
        parent = {start: None}
        self.stack = [start]
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            if self.visited[node]:
                continue
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(node, rows, cols):
                if arr[nb] == OPEN and not self.visited[nb] and nb not in parent:
                    parent[nb] = node
                    self.stack.append(nb)

        path = reconstruct_path(parent, end) if found else []
        elapsed = time.perf_counter() - t0
        return search_result(self.ALGORITHM, found, path, explored, elapsed)
