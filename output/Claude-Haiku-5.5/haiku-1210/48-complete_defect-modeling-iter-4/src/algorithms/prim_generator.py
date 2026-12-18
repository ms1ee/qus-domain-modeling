"""Prim's algorithm based maze generation."""

import random

import numpy as np

from maze_utils import DIRECTIONS


class PrimGenerator:
    """Generate perfect mazes with randomised Prim's algorithm.

    Attributes:
        wall_vector: frontier walls, each as (cell_row, cell_col, dr, dc).
        visit_flags: boolean matrix of visited cells.
        memory: list of opened walls, as matrix coordinates (row, col).
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.wall_vector = []
        self.visit_flags = None
        self.memory = []

    def _add_walls(self, r, c, cell_rows, cell_cols):
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not self.visit_flags[nr, nc]:
                self.wall_vector.append((r, c, dr, dc))

    def generate(self, cell_rows, cell_cols, start_cell):
        """Generate a maze of ``cell_rows`` x ``cell_cols`` cells.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 and 1.
        """
        maze = np.ones((2 * cell_rows + 1, 2 * cell_cols + 1), dtype=np.uint8)
        self.visit_flags = np.zeros((cell_rows, cell_cols), dtype=bool)
        self.wall_vector = []
        self.memory = []

        sr, sc = start_cell
        self.visit_flags[sr, sc] = True
        maze[2 * sr + 1, 2 * sc + 1] = 0
        self._add_walls(sr, sc, cell_rows, cell_cols)

        while self.wall_vector:
            idx = self.rng.randrange(len(self.wall_vector))
            # Swap-remove for O(1) deletion.
            self.wall_vector[idx], self.wall_vector[-1] = self.wall_vector[-1], self.wall_vector[idx]
            r, c, dr, dc = self.wall_vector.pop()
            nr, nc = r + dr, c + dc
            if self.visit_flags[nr, nc]:
                continue
            wall_pos = (2 * r + 1 + dr, 2 * c + 1 + dc)
            maze[wall_pos] = 0
            maze[2 * nr + 1, 2 * nc + 1] = 0
            self.memory.append(wall_pos)
            self.visit_flags[nr, nc] = True
            self._add_walls(nr, nc, cell_rows, cell_cols)

        return maze
