"""Breadth-first search pathfinding (guaranteed shortest path)."""

from __future__ import annotations

from collections import deque

import numpy as np

from .common import BaseSolver, open_neighbors, reconstruct_path


class BFSSolver(BaseSolver):
    """Queue-based breadth-first search.

    queue: FIFO frontier (collections.deque).
    visited: boolean map of discovered cells.
    """

    name = "bfs"

    def __init__(self) -> None:
        self.queue: deque = deque()
        self.visited: np.ndarray | None = None

    def _search(self, arr, start, end):
        self.visited = np.zeros(arr.shape, dtype=bool)
        self.visited[start] = True
        self.queue = deque([start])
        parent = {start: None}
        explored = 0
        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(arr, current):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = current
                    self.queue.append(nb)
        return [], explored
