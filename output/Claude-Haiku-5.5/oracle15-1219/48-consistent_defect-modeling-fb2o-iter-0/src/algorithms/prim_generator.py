"""Prim's algorithm maze generation using per-cell wall status vectors."""

from __future__ import annotations

import random

import numpy as np

from .common import prepare_lattice

PARITY = 1
# Wall/direction order: index d -> wall slot d+1. 0=top,1=right,2=bottom,3=left.
WALL_DIRS = ((-1, 0), (0, 1), (1, 0), (0, -1))


class PrimGenerator:
    """Generates a perfect maze with Prim's algorithm.

    wall_grid has depth 5 per cell: index 0 = visited flag,
    1 = top wall, 2 = right wall, 3 = bottom wall, 4 = left wall (True = closed).
    memory: frontier walls as (cell_row, cell_col, direction) tuples.
    """

    def __init__(self, size, start_point=(1, 1), seed=None) -> None:
        (
            self.rows,
            self.cols,
            start,
            end,
            self.cell_rows,
            self.cell_cols,
        ) = prepare_lattice(size, start_point, PARITY)
        self.start_point = [int(start[0]), int(start[1])]
        self.end_point = [int(end[0]), int(end[1])]
        self.wall_grid = np.zeros((self.cell_rows, self.cell_cols, 5), dtype=bool)
        self.memory: list = []
        self._rng = random.Random(seed)

    def generate(self) -> np.ndarray:
        """Generate and return the maze matrix (int32, 0 = path, 1 = wall)."""
        grid = self.wall_grid
        grid[:] = False
        grid[:, :, 1:] = True

        si = (self.start_point[0] - PARITY) // 2
        sj = (self.start_point[1] - PARITY) // 2
        grid[si, sj, 0] = True
        self.memory = [(si, sj, d) for d in range(4)]

        while self.memory:
            idx = self._rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            ci, cj, d = self.memory.pop()
            dr, dc = WALL_DIRS[d]
            ni, nj = ci + dr, cj + dc
            if not (0 <= ni < self.cell_rows and 0 <= nj < self.cell_cols):
                continue
            if grid[ni, nj, 0]:
                continue
            grid[ci, cj, d + 1] = False
            grid[ni, nj, (d + 2) % 4 + 1] = False
            grid[ni, nj, 0] = True
            for nd in range(4):
                self.memory.append((ni, nj, nd))

        return self._to_matrix()

    def _to_matrix(self) -> np.ndarray:
        mat = np.ones((self.rows, self.cols), dtype=np.int32)
        grid = self.wall_grid
        for ci in range(self.cell_rows):
            for cj in range(self.cell_cols):
                if not grid[ci, cj, 0]:
                    continue
                r = PARITY + 2 * ci
                c = PARITY + 2 * cj
                mat[r, c] = 0
                if not grid[ci, cj, 2] and cj + 1 < self.cell_cols:
                    mat[r, c + 1] = 0
                if not grid[ci, cj, 3] and ci + 1 < self.cell_rows:
                    mat[r + 1, c] = 0
        return mat
