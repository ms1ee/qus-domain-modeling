"""Depth-first (recursive backtracker) maze generation.

The maze is built on a lattice of cells located at even indices. Odd
indices hold passages or walls between neighbouring cells.
"""

import numpy as np

from config import OPEN, WALL
from grid_utils import DIRECTIONS


class DFSGenerator:
    """Generates perfect mazes with an iterative depth-first search."""

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=(0, 0), rng=None):
        """Generate a size x size maze.

        Args:
            size: odd integer >= 3 (matrix dimension).
            start_point: [row, col] even-even coordinate used as carving origin.
            rng: optional numpy random Generator.

        Returns:
            numpy.ndarray (uint8) with 0 = open, 1 = wall.
        """
        if size < 3 or size % 2 == 0:
            raise ValueError("size must be an odd integer >= 3")
        if rng is None:
            rng = np.random.default_rng()
        cells = (size + 1) // 2
        self.maze_map = np.full((size, size), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)

        start_cell = (int(start_point[0]) // 2, int(start_point[1]) // 2)
        self.maze_state[start_cell] = 1
        self.maze_map[2 * start_cell[0], 2 * start_cell[1]] = OPEN
        self.memory = [start_cell]

        while self.memory:
            cr, cc = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < cells and 0 <= nc < cells and self.maze_state[nr, nc] == 0:
                    options.append((nr, nc, dr, dc))
            if not options:
                self.memory.pop()
                continue
            nr, nc, dr, dc = options[int(rng.integers(len(options)))]
            self.maze_map[2 * cr + dr, 2 * cc + dc] = OPEN
            self.maze_map[2 * nr, 2 * nc] = OPEN
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))

        return self.maze_map
