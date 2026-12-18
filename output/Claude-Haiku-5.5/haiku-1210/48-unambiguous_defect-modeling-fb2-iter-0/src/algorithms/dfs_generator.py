"""Depth-first (recursive backtracker) maze generation.

The maze matrix (`maze_map`) has walls=1 and paths=0. A cell-level visit
matrix (`maze_state`) tracks which cells have been carved. The `memory` list
records the order in which cells were visited; the DFS stack chooses a random
unvisited neighbour of the current cell at every step.
"""

import random

import numpy as np

from config import PATH_VALUE, WALL_VALUE

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect mazes with an iterative depth-first search."""

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_map = None
        self.maze_state = None

    def generate(self, rows, cols, start_cell):
        """Generate a maze of shape (rows, cols).

        Args:
            rows: Odd number of matrix rows (>= 3).
            cols: Odd number of matrix columns (>= 3).
            start_cell: Odd (row, col) matrix coordinate of the start cell.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
        """
        cell_rows = (rows - 1) // 2
        cell_cols = (cols - 1) // 2
        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.memory = []

        start_i = (start_cell[0] - 1) // 2
        start_j = (start_cell[1] - 1) // 2
        self.maze_map[start_cell[0], start_cell[1]] = PATH_VALUE
        self.maze_state[start_i, start_j] = 1
        self.memory.append((start_i, start_j))
        stack = [(start_i, start_j)]

        while stack:
            cur_i, cur_j = stack[-1]
            candidates = []
            for d_i, d_j in DIRECTIONS:
                n_i, n_j = cur_i + d_i, cur_j + d_j
                if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and not self.maze_state[n_i, n_j]:
                    candidates.append((n_i, n_j, d_i, d_j))
            if not candidates:
                stack.pop()
                continue
            n_i, n_j, d_i, d_j = self.rng.choice(candidates)
            # Carve the wall between the current cell and the chosen neighbour,
            # then the neighbour itself.
            self.maze_map[2 * cur_i + 1 + d_i, 2 * cur_j + 1 + d_j] = PATH_VALUE
            self.maze_map[2 * n_i + 1, 2 * n_j + 1] = PATH_VALUE
            self.maze_state[n_i, n_j] = 1
            stack.append((n_i, n_j))
            self.memory.append((n_i, n_j))

        return self.maze_map
