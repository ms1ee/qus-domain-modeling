"""Prim's algorithm maze generator."""

import random

import numpy as np

from algorithms.common import STEPS


class PrimGenerator:
    """Generate a perfect maze using randomised Prim's algorithm.

    Attributes:
        visit_flags: uint8 matrix over cells, 1 = cell already in the maze.
        wall_status: uint8 maze matrix (rows, cols), 1 = wall, 0 = open.
        memory: list of candidate walls, each stored as ((r, c), (r2, c2))
            meaning a wall between an in-maze cell and a neighbouring cell.
    """

    def __init__(self, rows, cols, start_point, seed=None):
        self.rows = int(rows)
        self.cols = int(cols)
        self.start_point = [int(start_point[0]), int(start_point[1])]
        self.cell_rows = (self.rows + 1) // 2
        self.cell_cols = (self.cols + 1) // 2
        self.visit_flags = np.zeros((self.cell_rows, self.cell_cols), dtype=np.uint8)
        self.wall_status = np.ones((self.rows, self.cols), dtype=np.uint8)
        self.memory = []
        self.rng = random.Random(seed)

    def _add_walls(self, cell_r, cell_c):
        """Add walls from a cell to all neighbouring unvisited cells."""
        for d_r, d_c in STEPS:
            n_r, n_c = cell_r + d_r, cell_c + d_c
            if (
                0 <= n_r < self.cell_rows
                and 0 <= n_c < self.cell_cols
                and self.visit_flags[n_r, n_c] == 0
            ):
                self.memory.append(((cell_r, cell_c), (n_r, n_c)))

    def generate(self):
        """Generate the maze and return a copy of the maze matrix."""
        start_r = self.start_point[0] // 2
        start_c = self.start_point[1] // 2
        self.visit_flags[start_r, start_c] = 1
        self.wall_status[2 * start_r, 2 * start_c] = 0
        self.memory = []
        self._add_walls(start_r, start_c)

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            (f_r, f_c), (t_r, t_c) = self.memory.pop()
            if self.visit_flags[t_r, t_c]:
                continue
            self.visit_flags[t_r, t_c] = 1
            self.wall_status[2 * t_r, 2 * t_c] = 0
            # Open the wall between the two cells.
            self.wall_status[f_r + t_r, f_c + t_c] = 0
            self._add_walls(t_r, t_c)

        return self.wall_status.copy()
