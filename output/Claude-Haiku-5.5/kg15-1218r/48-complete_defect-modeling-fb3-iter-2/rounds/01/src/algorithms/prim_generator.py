"""Prim's algorithm maze generation."""

import random

import numpy as np


class PrimGenerator:
    """Generates a perfect maze with randomized Prim's algorithm.

    visit_flags: bool matrix, one flag per maze cell.
    wall_status: uint8 maze matrix (1 = wall, 0 = open).
    memory: list of candidate walls (wall_row, wall_col, new_cell_row, new_cell_col).
    """

    OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.visit_flags = None
        self.wall_status = None
        self.memory = []
        self._cell_shape = (0, 0)

    def generate(self, rows, cols, start_cell):
        """Generate a maze of odd dimensions rows x cols from start_cell."""
        cell_rows = (rows - 1) // 2
        cell_cols = (cols - 1) // 2
        self._cell_shape = (cell_rows, cell_cols)
        self.visit_flags = np.zeros((cell_rows, cell_cols), dtype=bool)
        self.wall_status = np.ones((rows, cols), dtype=np.uint8)
        self.memory = []

        s_row, s_col = start_cell
        self.visit_flags[s_row, s_col] = True
        self.wall_status[2 * s_row + 1, 2 * s_col + 1] = 0
        self._add_frontier(s_row, s_col)

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            w_row, w_col, n_row, n_col = self.memory.pop()
            if self.visit_flags[n_row, n_col]:
                continue
            self.wall_status[w_row, w_col] = 0
            self.wall_status[2 * n_row + 1, 2 * n_col + 1] = 0
            self.visit_flags[n_row, n_col] = True
            self._add_frontier(n_row, n_col)

        return self.wall_status

    def _add_frontier(self, row, col):
        """Record walls around a newly visited cell that lead to unvisited cells."""
        cell_rows, cell_cols = self._cell_shape
        for d_row, d_col in self.OFFSETS:
            n_row, n_col = row + d_row, col + d_col
            if (0 <= n_row < cell_rows and 0 <= n_col < cell_cols
                    and not self.visit_flags[n_row, n_col]):
                self.memory.append((2 * row + 1 + d_row, 2 * col + 1 + d_col, n_row, n_col))
