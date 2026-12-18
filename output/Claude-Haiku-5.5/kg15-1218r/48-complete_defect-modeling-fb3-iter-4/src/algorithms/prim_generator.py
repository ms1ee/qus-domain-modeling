"""Prim's algorithm maze generation over a cell lattice."""

import random

import numpy as np


class PrimGenerator:
    """Carves a perfect maze with randomized Prim's algorithm.

    visit_flags: one bool per cell (flattened cell grid) marking visited cells
    wall_status: pending frontier walls, each (wall_row, wall_col, cell_row, cell_col)
    memory:      walls that were opened, in the order they were opened
    """

    def __init__(self):
        self.visit_flags = []
        self.wall_status = []
        self.memory = []
        self._rows = 0
        self._cols = 0
        self._cell_cols = 0

    def _cell_index(self, row, col):
        return (row // 2) * self._cell_cols + col // 2

    def _add_frontier(self, row, col):
        for d_row, d_col in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < self._rows and 0 <= n_col < self._cols:
                if not self.visit_flags[self._cell_index(n_row, n_col)]:
                    self.wall_status.append((row + d_row // 2, col + d_col // 2, n_row, n_col))

    def generate(self, rows, cols, start_point, rng=None):
        """Generate a maze of shape (rows, cols) starting from start_point.

        Returns a numpy.ndarray of dtype uint8 containing only 0 and 1.
        """
        if rng is None:
            rng = random.Random()
        self._rows, self._cols = rows, cols
        self._cell_cols = (cols + 1) // 2
        cell_rows = (rows + 1) // 2
        self.visit_flags = [False] * (cell_rows * self._cell_cols)
        self.wall_status = []
        self.memory = []

        maze = np.ones((rows, cols), dtype=np.uint8)
        s_row, s_col = start_point
        maze[s_row, s_col] = 0
        self.visit_flags[self._cell_index(s_row, s_col)] = True
        self._add_frontier(s_row, s_col)

        while self.wall_status:
            idx = rng.randrange(len(self.wall_status))
            self.wall_status[idx] = self.wall_status[-1]
            w_row, w_col, n_row, n_col = self.wall_status.pop()
            n_index = self._cell_index(n_row, n_col)
            if self.visit_flags[n_index]:
                continue
            maze[w_row, w_col] = 0
            maze[n_row, n_col] = 0
            self.visit_flags[n_index] = True
            self.memory.append((w_row, w_col, n_row, n_col))
            self._add_frontier(n_row, n_col)

        return maze
