"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from common import make_result, normalize_point, open_neighbors, reconstruct_path


class BFSSolver:
    """Queue-based breadth-first search that guarantees the shortest path."""

    algorithm = "bfs"

    def __init__(self):
        self.visited = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        start = tuple(normalize_point(start_point, "start_point"))
        end = tuple(normalize_point(end_point, "end_point"))
        began = time.perf_counter()

        self.visited = np.zeros(maze_matrix.shape, dtype=bool)
        self.queue = deque([start])
        self.visited[start] = True
        parent = {}
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze_matrix, node[0], node[1]):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = node
                    self.queue.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return make_result(self.algorithm, found, path, explored, elapsed)
