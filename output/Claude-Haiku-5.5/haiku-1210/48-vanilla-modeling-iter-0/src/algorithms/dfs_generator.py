"""Depth-first search (recursive backtracker) maze generator."""

import random

import numpy as np

from algorithms.common import DIRECTIONS, snap_start_point, validate_size


class DFSGenerator:
    """Generates perfect mazes with an iterative DFS using an explicit memory stack.

    Cells are placed at even row/column indices; odd indices are passages
    between cells. The result is acyclic and fully connected.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.size = 0
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze of shape (size, size) and return it as uint8 (0 path, 1 wall)."""
        size = validate_size(size)
        start_row, start_col = snap_start_point(start_point, size)
        rng = rng if rng is not None else random.Random()

        self.size = size
        self.maze_map = np.ones((size, size), dtype=np.uint8)   # maze shape
        self.maze_state = np.zeros((size, size), dtype=np.uint8)  # visit status
        self.memory = [(start_row, start_col)]

        self.maze_map[start_row, start_col] = 0
        self.maze_state[start_row, start_col] = 1

        while self.memory:
            row, col = self.memory[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if 0 <= n_row < size and 0 <= n_col < size and self.maze_state[n_row, n_col] == 0:
                    candidates.append((n_row, n_col, row + d_row, col + d_col))
            if not candidates:
                self.memory.pop()  # backtrack
                continue
            n_row, n_col, w_row, w_col = rng.choice(candidates)
            self.maze_map[w_row, w_col] = 0
            self.maze_map[n_row, n_col] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
