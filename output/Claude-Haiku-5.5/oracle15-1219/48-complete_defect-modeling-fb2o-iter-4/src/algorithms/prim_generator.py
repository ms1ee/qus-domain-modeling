"""Prim's algorithm maze generation."""

import random

import numpy as np

from algorithms.common import UNIT_DIRECTIONS, validate_size, aligned_start


class PrimGenerator:
    """Generates perfect mazes by growing a tree from frontier walls.

    Attributes:
        visit_flags: flat list of booleans marking visited cells (row-major).
        wall_status: flat list of booleans, True means wall, False means open.
        memory: list of frontier walls as (wall_row, wall_col, cell_row, cell_col).
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.visit_flags = []
        self.wall_status = []
        self.memory = []
        self.maze_map = None

    def _index(self, row, col, size):
        return row * size + col

    def _visit(self, row, col, size):
        """Mark a cell as visited, open it, and register its frontier walls."""
        self.visit_flags[self._index(row, col, size)] = True
        self.wall_status[self._index(row, col, size)] = False
        for d_row, d_col in UNIT_DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if (0 <= n_row < size and 0 <= n_col < size
                    and not self.visit_flags[self._index(n_row, n_col, size)]):
                self.memory.append((row + d_row, col + d_col, n_row, n_col))

    def generate(self, size, start_point=(0, 0)):
        """Generate a maze of shape (size, size) starting at start_point.

        Returns a uint8 numpy array containing only 0 and 1.
        """
        size = validate_size(size)
        start_row, start_col = aligned_start(start_point, size)

        self.visit_flags = [False] * (size * size)
        self.wall_status = [True] * (size * size)
        self.memory = []
        self._visit(start_row, start_col, size)

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            wall_row, wall_col, cell_row, cell_col = self.memory[idx]
            self.memory[idx] = self.memory[-1]
            self.memory.pop()
            if self.visit_flags[self._index(cell_row, cell_col, size)]:
                continue
            self.wall_status[self._index(wall_row, wall_col, size)] = False
            self._visit(cell_row, cell_col, size)

        self.maze_map = np.array(self.wall_status, dtype=np.uint8).reshape(size, size)
        return self.maze_map.copy()
