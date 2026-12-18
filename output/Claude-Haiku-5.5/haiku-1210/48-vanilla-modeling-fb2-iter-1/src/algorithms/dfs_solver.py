"""Depth-first search pathfinding."""

import time

import numpy as np

from common import make_result, normalize_point, open_neighbors, reconstruct_path


class DFSSolver:
    """Stack-based depth-first search; the returned path follows the DFS tree."""

    algorithm = "dfs"

    def __init__(self):
        self.visited = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        start = tuple(normalize_point(start_point, "start_point"))
        end = tuple(normalize_point(end_point, "end_point"))
        began = time.perf_counter()

        self.visited = np.zeros(maze_matrix.shape, dtype=bool)
        self.stack = [start]
        self.visited[start] = True
        parent = {}
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze_matrix, node[0], node[1]):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = node
                    self.stack.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return make_result(self.algorithm, found, path, explored, elapsed)
