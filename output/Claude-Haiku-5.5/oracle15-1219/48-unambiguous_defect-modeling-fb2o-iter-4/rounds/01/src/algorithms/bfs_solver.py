"""Breadth-first search pathfinding (shortest path on unit-cost grids)."""
from __future__ import annotations

from collections import deque
from time import perf_counter
from typing import Deque, Optional

import numpy as np

from .common import SearchResult, grid_neighbors, prepare_search, reconstruct_path


class BFSSolver:
    """Finds a shortest path using a queue based breadth-first search.

    Attributes:
        visited: boolean matrix of visited cells.
        queue: the FIFO queue used during the last search.
    """

    def __init__(self) -> None:
        self.visited: Optional[np.ndarray] = None
        self.queue: Deque[tuple] = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for a shortest path from start_point to end_point."""
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        rows, cols = len(grid), len(grid[0])
        self.visited = np.zeros((rows, cols), dtype=bool)
        self.queue = deque([start])
        self.visited[start[0], start[1]] = True
        parent = {start: None}

        explored = 0
        found = False
        t0 = perf_counter()
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in grid_neighbors(grid, node):
                if not self.visited[nb[0], nb[1]]:
                    self.visited[nb[0], nb[1]] = True
                    parent[nb] = node
                    self.queue.append(nb)
        elapsed = perf_counter() - t0

        if not found:
            return SearchResult([], explored, elapsed, 0)
        path = reconstruct_path(parent, end)
        return SearchResult(path, explored, elapsed, len(path) - 1)
