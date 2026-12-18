"""Depth-first search maze generator (recursive backtracker, iterative form)."""

import random

import numpy as np

from algorithms.common import STEPS


class DFSGenerator:
    """Generate a perfect maze with a DFS-based random walk.

    Cells live at even matrix coordinates (2i, 2j); odd coordinates between
    cells are carved as passages when two cells are connected.

    Attributes:
        maze_map: uint8 matrix (rows, cols), 1 = wall, 0 = open.
        maze_state: uint8 matrix over cells, 1 = visited.
        memory: DFS stack of visited cells (in cell coordinates).
    """

    def __init__(self, rows, cols, start_point, seed=None):
        self.rows = int(rows)
        self.cols = int(cols)
        self.start_point = [int(start_point[0]), int(start_point[1])]
        self.cell_rows = (self.rows + 1) // 2
        self.cell_cols = (self.cols + 1) // 2
        self.maze_map = np.ones((self.rows, self.cols), dtype=np.uint8)
        self.maze_state = np.zeros((self.cell_rows, self.cell_cols), dtype=np.uint8)
        self.memory = []
        self.rng = random.Random(seed)

    def generate(self):
        """Generate the maze and return a copy of the maze matrix."""
        start_r = self.start_point[0] // 2
        start_c = self.start_point[1] // 2
        self.maze_state[start_r, start_c] = 1
        self.maze_map[2 * start_r, 2 * start_c] = 0
        self.memory = [(start_r, start_c)]

        while self.memory:
            cur_r, cur_c = self.memory[-1]
            options = []
            for d_r, d_c in STEPS:
                n_r, n_c = cur_r + d_r, cur_c + d_c
                if (
                    0 <= n_r < self.cell_rows
                    and 0 <= n_c < self.cell_cols
                    and self.maze_state[n_r, n_c] == 0
                ):
                    options.append((n_r, n_c))
            if not options:
                self.memory.pop()
                continue
            n_r, n_c = self.rng.choice(options)
            self.maze_state[n_r, n_c] = 1
            self.maze_map[2 * n_r, 2 * n_c] = 0
            # Carve the wall between the two neighbouring cells.
            self.maze_map[cur_r + n_r, cur_c + n_c] = 0
            self.memory.append((n_r, n_c))

        return self.maze_map.copy()
