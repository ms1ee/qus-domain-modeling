"""Depth-first search pathfinding."""

from __future__ import annotations

import numpy as np

from algorithms.base import BaseSolver, open_neighbors, reconstruct_path


class DFSSolver(BaseSolver):
    """Stack-based depth-first search. Paths are not guaranteed shortest."""

    algorithm_name = "dfs"

    def __init__(self):
        super().__init__()
        self.stack = []

    def _search(self, grid, rows, cols, start, end):
        self.visit_status = np.zeros((rows, cols), dtype=bool)
        self.stack = [(start, None)]
        parent = {}
        explored = 0
        while self.stack:
            node, prev = self.stack.pop()
            r, c = node
            if self.visit_status[r, c]:
                continue
            self.visit_status[r, c] = True
            parent[node] = prev
            explored += 1
            if node == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(grid, rows, cols, r, c):
                if not self.visit_status[nb[0], nb[1]]:
                    self.stack.append((nb, node))
        return None, explored
