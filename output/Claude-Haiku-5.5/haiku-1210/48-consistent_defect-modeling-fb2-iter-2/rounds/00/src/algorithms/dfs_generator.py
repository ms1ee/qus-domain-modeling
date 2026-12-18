"""Randomized depth-first maze generation (recursive backtracker)."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.maze_grid import CellGrid, resolve_start

DFS_OFFSET = 0
DFS_DEFAULT_START = (0, 0)


class DFSGenerator:
    """Generates an acyclic, connected maze using a DFS with an explicit stack."""

    algorithm_name = "dfs"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.memory: List[Tuple[int, int]] = []

    def generate(self, size: int, start_point=DFS_DEFAULT_START) -> np.ndarray:
        """Return a uint8 maze matrix (0 = path, 1 = wall) carved from start_point."""
        grid = CellGrid(size, DFS_OFFSET)
        start = resolve_start(size, DFS_OFFSET, start_point, DFS_DEFAULT_START)
        si, sj = grid.index_of(start)
        grid.cells[si][sj].visited = True
        self.memory = [(si, sj)]
        while self.memory:
            i, j = self.memory[-1]
            options = [
                (ni, nj)
                for ni, nj in grid.neighbors(i, j)
                if not grid.cells[ni][nj].visited
            ]
            if not options:
                self.memory.pop()
                continue
            ni, nj = self.rng.choice(options)
            grid.open_wall((i, j), (ni, nj))
            grid.cells[ni][nj].visited = True
            self.memory.append((ni, nj))
        return grid.to_matrix(np.uint8)
