"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

from __future__ import annotations

from collections import deque

import numpy as np

from algorithms.base import BaseSolver, open_neighbors, reconstruct_path


class BFSSolver(BaseSolver):
    """Queue-based breadth-first search that returns a shortest path."""

    algorithm_name = "bfs"

    def __init__(self):
        super().__init__()
        self.queue = deque()

    def _search(self, grid, rows, cols, start, end):
        self.visit_status = np.zeros((rows, cols), dtype=bool)
        self.queue = deque([start])
        self.visit_status[start[0], start[1]] = True
        parent = {start: None}
        explored = 0
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                return reconstruct_path(parent, end), explored
            r, c = node
            for nb in open_neighbors(grid, rows, cols, r, c):
                if not self.visit_status[nb[0], nb[1]]:
                    self.visit_status[nb[0], nb[1]] = True
                    parent[nb] = node
                    self.queue.append(nb)
        return None, explored
