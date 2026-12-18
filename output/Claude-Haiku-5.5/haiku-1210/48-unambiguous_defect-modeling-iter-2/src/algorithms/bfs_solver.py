"""Breadth-first pathfinding (guaranteed shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.base import PathResult, PathSolver, open_neighbors, reconstruct_path


class BFSSolver(PathSolver):
    """Expands the frontier layer by layer using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        super().__init__()
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        maze = np.asarray(maze_matrix)
        start = self._as_tuple(start_point)
        end = self._as_tuple(end_point)

        began = time.perf_counter()
        self.visit_status = np.zeros(maze.shape, dtype=np.uint8)
        self.visit_status[start] = 1
        parents = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node[0], node[1]):
                if nb not in parents:
                    parents[nb] = node
                    self.visit_status[nb] = 1
                    self.queue.append(nb)

        elapsed = time.perf_counter() - began
        if not found:
            return PathResult(path=[], nodes_explored=explored, search_time=elapsed, path_length=0, found=False)
        path = reconstruct_path(parents, end)
        return PathResult(path=path, nodes_explored=explored, search_time=elapsed,
                          path_length=len(path), found=True)
