"""Depth-first search (recursive backtracker) maze generation."""

import random

import numpy as np


class DFSGenerator:
    """Carves a perfect maze using an explicit DFS memory stack.

    maze_map: full maze matrix (uint8, 1 = wall, 0 = open).
    maze_state: cell visit status matrix (bool), one entry per maze cell.
    memory: stack of visited cell indices used for backtracking.
    """

    OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, rows, cols, start_cell):
        """Generate a maze of odd dimensions rows x cols.

        start_cell is the (row, col) index of the starting maze cell.
        Returns the maze matrix as a numpy.ndarray of dtype uint8.
        """
        cell_rows = (rows - 1) // 2
        cell_cols = (cols - 1) // 2
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)

        cur_row, cur_col = start_cell
        self.maze_state[cur_row, cur_col] = True
        self.maze_map[2 * cur_row + 1, 2 * cur_col + 1] = 0
        self.memory = [(cur_row, cur_col)]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in self.OFFSETS:
                n_row, n_col = row + d_row, col + d_col
                if (0 <= n_row < cell_rows and 0 <= n_col < cell_cols
                        and not self.maze_state[n_row, n_col]):
                    options.append((n_row, n_col, d_row, d_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col, d_row, d_col = self.rng.choice(options)
            self.maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = True
            self.memory.append((n_row, n_col))

        return self.maze_map
