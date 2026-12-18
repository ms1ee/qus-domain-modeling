"""Depth-first search pathfinding."""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

from algorithms.base import PathSolver, reconstruct_path, visit_matrix
from algorithms.common import Coord, open_neighbors


class DFSSolver(PathSolver):
    """Stack-based depth-first search.

    Finds a valid path with low memory use, but not necessarily the shortest.

    Attributes:
        visit_status: uint8 matrix of visited nodes from the last search.
        memory: the search stack of the last search.
    """

    name = "dfs"

    def __init__(self) -> None:
        super().__init__()
        self.visit_status: Optional[np.ndarray] = None
        self.memory: List[Coord] = []

    def _search(self, grid: List[List[int]], start: Coord,
                end: Coord) -> Tuple[Optional[List[Coord]], int]:
        n_rows, n_cols = len(grid), len(grid[0])
        visited = [[False] * n_cols for _ in range(n_rows)]
        parent = {}
        stack: List[Coord] = [start]
        self.memory = stack
        visited[start[0]][start[1]] = True
        explored = 0

        while stack:
            current = stack.pop()
            explored += 1
            if current == end:
                self.visit_status = visit_matrix(visited)
                return reconstruct_path(parent, start, end), explored
            for nb in open_neighbors(grid, current[0], current[1]):
                if not visited[nb[0]][nb[1]]:
                    visited[nb[0]][nb[1]] = True
                    parent[nb] = current
                    stack.append(nb)

        self.visit_status = visit_matrix(visited)
        return None, explored
