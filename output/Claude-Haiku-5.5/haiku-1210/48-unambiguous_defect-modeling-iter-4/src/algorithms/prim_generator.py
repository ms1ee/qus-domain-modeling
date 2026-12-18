"""Prim-style maze generation.

Each cell is described by a depth-5 vector: channel 0 is the visit flag and
channels 1..4 are the wall flags up, down, left and right (1 = wall present).
"""

import numpy as np

from config import OPEN, WALL
from grid_utils import DIRECTIONS


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm."""

    def __init__(self):
        self.wall_status = None
        self.visit_flags = None
        self.memory = []

    def generate(self, size, start_point=(0, 0), rng=None):
        """Generate a size x size maze.

        Args:
            size: odd integer >= 3 (matrix dimension).
            start_point: [row, col] even-even coordinate used as the seed cell.
            rng: optional numpy random Generator.

        Returns:
            numpy.ndarray (uint8) with 0 = open, 1 = wall.
        """
        if size < 3 or size % 2 == 0:
            raise ValueError("size must be an odd integer >= 3")
        if rng is None:
            rng = np.random.default_rng()
        cells = (size + 1) // 2
        self.wall_status = np.ones((cells, cells, 5), dtype=np.uint8)
        self.wall_status[:, :, 0] = 0
        self.visit_flags = self.wall_status[:, :, 0]
        self.memory = []

        start_cell = (int(start_point[0]) // 2, int(start_point[1]) // 2)
        self._mark_visited(start_cell)
        self._push_frontier(start_cell)

        while self.memory:
            idx = int(rng.integers(len(self.memory)))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            cr, cc, d = self.memory.pop()
            dr, dc = DIRECTIONS[d]
            nr, nc = cr + dr, cc + dc
            if self.visit_flags[nr, nc]:
                continue
            self.wall_status[cr, cc, 1 + d] = 0
            self.wall_status[nr, nc, 1 + (d ^ 1)] = 0
            self._mark_visited((nr, nc))
            self._push_frontier((nr, nc))

        return self.to_maze_matrix(size)

    def _mark_visited(self, cell):
        self.visit_flags[cell] = 1

    def _push_frontier(self, cell):
        cells = self.visit_flags.shape[0]
        cr, cc = cell
        for d, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = cr + dr, cc + dc
            if 0 <= nr < cells and 0 <= nc < cells and not self.visit_flags[nr, nc]:
                self.memory.append((cr, cc, d))

    def to_maze_matrix(self, size):
        """Convert the wall-status representation into the standard 0/1 maze."""
        cells = self.wall_status.shape[0]
        matrix = np.full((size, size), WALL, dtype=np.uint8)
        for r in range(cells):
            for c in range(cells):
                matrix[2 * r, 2 * c] = OPEN
                if c + 1 < cells and self.wall_status[r, c, 4] == 0:
                    matrix[2 * r, 2 * c + 1] = OPEN
                if r + 1 < cells and self.wall_status[r, c, 2] == 0:
                    matrix[2 * r + 1, 2 * c] = OPEN
        return matrix
