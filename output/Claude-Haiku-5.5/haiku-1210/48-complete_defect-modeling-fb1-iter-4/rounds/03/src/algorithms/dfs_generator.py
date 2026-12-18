"""Depth-first search maze generation on a lattice of cells."""

import random

import numpy as np

from algorithms.common import OPEN, WALL, carve_connection, lattice_anchor, lattice_end

LATTICE_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


class DFSGenerator:
    """Generates perfect mazes with a randomized depth-first walk.

    Attributes:
        memory: stack of lattice cells visited by the walk.
        maze_map: the maze matrix (1 = wall, 0 = open).
        maze_state: visit status matrix (1 = visited lattice cell).
    """

    algorithm_name = "dfs"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_map = None
        self.maze_state = None

    def generate(self, rows, cols, start_point=(0, 0)):
        """Generate a maze.

        Returns:
            tuple: (maze_matrix, start_point, end_point) where maze_matrix is a
            uint8 numpy array and the points are [row, column] lists.
        """
        self.maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        start = (int(start_point[0]), int(start_point[1]))
        anchor = lattice_anchor(start)
        self.maze_state[anchor] = 1
        self.maze_map[anchor] = OPEN
        self.memory = [anchor]

        while self.memory:
            row, col = self.memory[-1]
            candidates = []
            for d_row, d_col in LATTICE_STEPS:
                n_row, n_col = row + d_row, col + d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and self.maze_state[n_row, n_col] == 0
                ):
                    candidates.append((n_row, n_col))
            if not candidates:
                self.memory.pop()
                continue
            n_row, n_col = self.rng.choice(candidates)
            self.maze_map[(row + n_row) // 2, (col + n_col) // 2] = OPEN
            self.maze_map[n_row, n_col] = OPEN
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        carve_connection(self.maze_map, start, anchor)
        end = lattice_end(rows, cols)
        return self.maze_map.copy(), [start[0], start[1]], [end[0], end[1]]
