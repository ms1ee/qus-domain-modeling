"""Depth-first search pathfinding with backtracking via parent links."""

from __future__ import annotations

import numpy as np

from .common import BaseSolver, open_neighbors, reconstruct_path


class DFSSolver(BaseSolver):
    """Stack-based depth-first search.

    stack: frontier stack of coordinates (LIFO gives depth-first order).
    visited: boolean map of expanded cells.
    """

    name = "dfs"

    def __init__(self) -> None:
        self.stack: list = []
        self.visited: np.ndarray | None = None

    def _search(self, arr, start, end):
        self.visited = np.zeros(arr.shape, dtype=bool)
        self.stack = [start]
        parent = {start: None}
        explored = 0
        while self.stack:
            current = self.stack.pop()
            if self.visited[current]:
                continue
            self.visited[current] = True
            explored += 1
            if current == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(arr, current):
                if not self.visited[nb] and nb not in parent:
                    parent[nb] = current
                    self.stack.append(nb)
        return [], explored
