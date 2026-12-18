"""Depth-first-search maze generation (recursive backtracker, iterative form)."""

import random

import numpy as np


class DFSGenerator:
    """Carves a perfect maze using a DFS stack stored in `memory`.

    maze_map:   the maze matrix (1 = wall, 0 = open)
    maze_state: visit status for every matrix position (1 = visited cell)
    memory:     the DFS stack of cells currently being expanded
    """

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, rows, cols, start_point, rng=None):
        """Generate a maze of shape (rows, cols) starting from start_point.

        start_point must be an even-indexed (cell) coordinate inside the maze.
        Returns a numpy.ndarray of dtype uint8 containing only 0 and 1.
        """
        if rng is None:
            rng = random.Random()
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)

        s_row, s_col = start_point
        self.maze_map[s_row, s_col] = 0
        self.maze_state[s_row, s_col] = 1
        self.memory = [(s_row, s_col)]

        while self.memory:
            row, col = self.memory[-1]
            candidates = []
            for d_row, d_col in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and self.maze_state[n_row, n_col] == 0:
                    candidates.append((n_row, n_col, d_row // 2, d_col // 2))
            if not candidates:
                self.memory.pop()
                continue
            n_row, n_col, w_row, w_col = candidates[rng.randrange(len(candidates))]
            self.maze_map[row + w_row, col + w_col] = 0
            self.maze_map[n_row, n_col] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
