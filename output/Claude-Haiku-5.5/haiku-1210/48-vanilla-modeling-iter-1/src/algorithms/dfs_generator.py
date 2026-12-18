"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from utils.grid import DIRECTIONS


class DFSGenerator:
    """Generates a perfect maze using an explicit DFS memory stack.

    Cells live on even row/column positions; odd positions are passages or walls.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, rows, cols, start_point):
        """Generate a (rows, cols) uint8 maze starting from an even-coordinate cell."""
        start_row, start_col = int(start_point[0]), int(start_point[1])
        if start_row % 2 or start_col % 2:
            raise ValueError("start point must be on a cell position (even row and column)")

        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.maze_map[start_row, start_col] = 0
        self.maze_state[start_row, start_col] = 1
        self.memory = [(start_row, start_col)]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and self.maze_state[n_row, n_col] == 0:
                    options.append((d_row, d_col))
            if options:
                d_row, d_col = self.rng.choice(options)
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                self.maze_map[row + d_row, col + d_col] = 0
                self.maze_map[n_row, n_col] = 0
                self.maze_state[n_row, n_col] = 1
                self.memory.append((n_row, n_col))
            else:
                self.memory.pop()

        return self.maze_map.copy()
