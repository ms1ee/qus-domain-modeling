"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from .grid_utils import DIRECTIONS, cell_count


class DFSGenerator:
    """Generate a perfect maze with an iterative depth-first search.

    Attributes:
        size: matrix side length.
        cells: number of logical cells per axis.
        maze_map: uint8 matrix, 0 for paths and 1 for walls.
        maze_state: uint8 cell visit status matrix (cells x cells).
        memory: DFS stack of visited cells used for backtracking.
    """

    def __init__(self, size, rng=None):
        self.size = int(size)
        self.cells = cell_count(self.size)
        self.maze_map = np.ones((self.size, self.size), dtype=np.uint8)
        self.maze_state = np.zeros((self.cells, self.cells), dtype=np.uint8)
        self.memory = []
        self.rng = rng if rng is not None else random.Random()

    def generate(self, start_point):
        """Generate the maze starting from ``start_point`` (matrix coordinates).

        ``start_point`` must lie on a cell position (even row and column).
        Returns the uint8 maze matrix.
        """
        start_row, start_col = start_point
        if start_row % 2 or start_col % 2:
            raise ValueError("start_point must lie on a cell position (even row and column)")
        start_cell = (start_row // 2, start_col // 2)
        self._open_cell(start_cell)
        self.memory.append(start_cell)

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row = row + d_row
                n_col = col + d_col
                if (0 <= n_row < self.cells and 0 <= n_col < self.cells
                        and self.maze_state[n_row, n_col] == 0):
                    options.append((n_row, n_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col = self.rng.choice(options)
            # The passage between two neighbouring cells lies at the sum of their indices.
            self.maze_map[row + n_row, col + n_col] = 0
            self._open_cell((n_row, n_col))
            self.memory.append((n_row, n_col))
        return self.maze_map

    def _open_cell(self, cell):
        row, col = cell
        self.maze_state[row, col] = 1
        self.maze_map[2 * row, 2 * col] = 0
