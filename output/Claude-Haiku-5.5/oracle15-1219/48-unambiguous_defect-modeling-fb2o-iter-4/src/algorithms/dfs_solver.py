"""Depth-first search pathfinding."""
from __future__ import annotations

from time import perf_counter
from typing import List, Optional

import numpy as np

from .common import SearchResult, grid_neighbors, prepare_search, reconstruct_path


class DFSSolver:
    """Finds a path using a stack based depth-first search.

    Attributes:
        visited: boolean matrix of visited cells.
        stack: the DFS stack used during the last search.
    """

    def __init__(self) -> None:
        self.visited: Optional[np.ndarray] = None
        self.stack: List[tuple] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for a path from start_point to end_point."""
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        rows, cols = len(grid), len(grid[0])
        self.visited = np.zeros((rows, cols), dtype=bool)
        self.stack = [start]
        self.visited[start[0], start[1]] = True
        parent = {start: None}

        explored = 0
        found = False
        t0 = perf_counter()
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in grid_neighbors(grid, node):
                if not self.visited[nb[0], nb[1]]:
                    self.visited[nb[0], nb[1]] = True
                    parent[nb] = node
                    self.stack.append(nb)
        elapsed = perf_counter() - t0

        if not found:
            return SearchResult([], explored, elapsed, 0)
        path = reconstruct_path(parent, end)
        return SearchResult(path, explored, elapsed, len(path) - 1)
