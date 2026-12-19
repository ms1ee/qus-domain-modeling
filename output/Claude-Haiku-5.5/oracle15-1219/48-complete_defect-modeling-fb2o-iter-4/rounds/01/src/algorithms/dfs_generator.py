"""Depth-first search (recursive backtracker) maze generation."""

import random

import numpy as np

from algorithms.common import UNIT_DIRECTIONS, validate_size, aligned_start


class DFSGenerator:
    """Generates perfect mazes by randomized depth-first carving.

    Attributes:
        maze_map: uint8 matrix (1 = wall, 0 = passage).
        maze_state: boolean matrix recording visited cells.
        memory: stack of cells used for backtracking.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=(0, 0)):
        """Generate a maze of shape (size, size) starting at start_point.

        Cells are located at even indices; odd indices hold walls or passages.
        Returns a uint8 numpy array containing only 0 and 1.
        """
        size = validate_size(size)
        start_row, start_col = aligned_start(start_point, size)

        self.maze_map = np.ones((size, size), dtype=np.uint8)
        self.maze_state = np.zeros((size, size), dtype=bool)
        self.maze_state[start_row, start_col] = True
        self.maze_map[start_row, start_col] = 0
        self.memory = [(start_row, start_col)]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in UNIT_DIRECTIONS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if 0 <= n_row < size and 0 <= n_col < size and not self.maze_state[n_row, n_col]:
                    options.append((d_row, d_col))
            if not options:
                self.memory.pop()
                continue
            d_row, d_col = self.rng.choice(options)
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            self.maze_map[row + d_row, col + d_col] = 0
            self.maze_map[n_row, n_col] = 0
            self.maze_state[n_row, n_col] = True
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
