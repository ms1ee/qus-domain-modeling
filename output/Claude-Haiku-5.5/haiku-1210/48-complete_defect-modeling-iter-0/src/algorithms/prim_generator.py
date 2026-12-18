"""Prim's algorithm maze generator."""
import random

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates perfect mazes using randomized Prim's algorithm.

    Attributes:
        visit_flags: bool matrix (rows, cols) of visited cells.
        wall_status: uint8 matrix (2*rows+1, 2*cols+1); 1 = wall, 0 = open.
        memory: list of candidate walls as (wall_row, wall_col, cell_row, cell_col).
    """

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.visit_flags = None
        self.wall_status = None
        self.memory = []

    def generate(self, rows, cols, start=(0, 0)):
        """Generate a maze with ``rows`` x ``cols`` cells starting from cell ``start``.

        Returns:
            numpy.ndarray (uint8) of shape (2*rows+1, 2*cols+1) with values 0/1.
        """
        self.visit_flags = np.zeros((rows, cols), dtype=bool)
        self.wall_status = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
        self.memory = []
        sr, sc = int(start[0]), int(start[1])

        self.visit_flags[sr, sc] = True
        self.wall_status[2 * sr + 1, 2 * sc + 1] = 0
        self._add_walls(sr, sc, rows, cols)

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            wr, wc, nr, nc = self.memory.pop(idx)
            if self.visit_flags[nr, nc]:
                continue
            self.wall_status[wr, wc] = 0
            self.visit_flags[nr, nc] = True
            self.wall_status[2 * nr + 1, 2 * nc + 1] = 0
            self._add_walls(nr, nc, rows, cols)

        return self.wall_status

    def _add_walls(self, r, c, rows, cols):
        """Push the walls surrounding cell (r, c) that lead to unvisited cells."""
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not self.visit_flags[nr, nc]:
                self.memory.append((2 * r + 1 + dr, 2 * c + 1 + dc, nr, nc))
