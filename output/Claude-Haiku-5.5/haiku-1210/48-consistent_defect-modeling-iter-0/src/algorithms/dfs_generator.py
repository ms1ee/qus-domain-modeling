"""Depth-first search (recursive backtracker) maze generation."""

import random

import numpy as np

from config import DIRECTIONS


class DFSGenerator:
    """Generates a perfect (acyclic, connected) maze with randomized DFS.

    maze_map: expanded maze matrix of shape (2*rows+1, 2*cols+1), uint8,
              values 0 (open) and 1 (wall).
    maze_state: visit status per cell, shape (rows, cols).
    memory: DFS stack of visited cells used for backtracking.
    """

    def __init__(self, rows, cols, rng=None):
        if rows < 1 or cols < 1:
            raise ValueError("rows and cols must be positive, got %s x %s" % (rows, cols))
        self.rows = int(rows)
        self.cols = int(cols)
        self._rng = rng if rng is not None else random.Random()
        self.maze_map = np.ones((2 * self.rows + 1, 2 * self.cols + 1), dtype=np.uint8)
        self.maze_state = np.zeros((self.rows, self.cols), dtype=np.uint8)
        self.memory = []

    def generate(self, start_cell=(0, 0)):
        """Carve a maze starting from ``start_cell`` (cell coordinates).

        Returns a copy of the maze matrix as numpy.ndarray(uint8).
        """
        start_row, start_col = int(start_cell[0]), int(start_cell[1])
        if not (0 <= start_row < self.rows and 0 <= start_col < self.cols):
            raise ValueError("start cell %s is out of range" % [start_row, start_col])

        self.maze_map.fill(1)
        self.maze_state.fill(0)
        self.maze_map[2 * start_row + 1, 2 * start_col + 1] = 0
        self.maze_state[start_row, start_col] = 1
        self.memory = [(start_row, start_col)]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if (0 <= n_row < self.rows and 0 <= n_col < self.cols
                        and not self.maze_state[n_row, n_col]):
                    options.append((n_row, n_col))
            if not options:
                # Backtrack: no unvisited neighbours remain.
                self.memory.pop()
                continue
            n_row, n_col = self._rng.choice(options)
            # Open the wall between the two cells and the new cell itself.
            self.maze_map[row + n_row + 1, col + n_col + 1] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
