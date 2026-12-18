"""Recursive-backtracker (DFS) maze generation."""

import random

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze on a cell grid using randomized depth-first search.

    Attributes:
        maze_map: uint8 matrix of shape (2*rows+1, 2*cols+1); 0 = open, 1 = wall.
        maze_state: uint8 matrix of shape (rows, cols); 1 = visited, 0 = unvisited.
        memory: list used as the DFS stack of visited cells.
    """

    def __init__(self, rows, cols, rng=None):
        self.rows = rows
        self.cols = cols
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.memory = []

    def generate(self, start_cell):
        """Carve a maze starting from the given cell (cell coordinates).

        Returns:
            numpy.ndarray (uint8) maze matrix with values 0 and 1.
        """
        start_row, start_col = start_cell
        self.maze_map[2 * start_row + 1, 2 * start_col + 1] = 0
        self.maze_state[start_row, start_col] = 1
        self.memory = [(start_row, start_col)]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < self.rows and 0 <= n_col < self.cols and not self.maze_state[n_row, n_col]:
                    options.append((d_row, d_col, n_row, n_col))
            if not options:
                self.memory.pop()
                continue
            d_row, d_col, n_row, n_col = self.rng.choice(options)
            self.maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
