"""Depth-first (recursive backtracker) maze generator.

The maze lives on a lattice of cells at even row/column indices; odd
positions between two cells are either carved (passage) or kept as walls.
The generator keeps a ``memory`` stack of visited cells and, from the top
of the stack, randomly expands to an unvisited neighbouring cell.
"""
import random

import numpy as np

from algorithms.common import normalize_generation_start, validate_size
from config import PASSAGE, WALL

CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


class DFSGenerator:
    """Generate mazes using depth-first search with backtracking."""

    algorithm_name = "dfs"

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []
        self.start_point = None

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols) positive dimensions.
            start_point: [row, col] starting point (default [0, 0]).
            seed: Optional random seed for reproducibility.

        Returns:
            numpy.ndarray: uint8 maze matrix with values 0 (passage) and 1 (wall).

        Raises:
            MazeInputError: If size or start point is invalid.
        """
        rows, cols = validate_size(size)
        start = normalize_generation_start(start_point, (rows, cols))
        rng = random.Random(seed)

        self.maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.start_point = start
        self.maze_map[start] = PASSAGE
        self.maze_state[start] = 1
        self.memory = [start]

        while self.memory:
            row, col = self.memory[-1]
            candidates = []
            for d_row, d_col in CELL_STEPS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and self.maze_state[n_row, n_col] == 0:
                    candidates.append((n_row, n_col))
            if not candidates:
                self.memory.pop()  # backtrack
                continue
            n_row, n_col = rng.choice(candidates)
            # Carve the wall between the current cell and the chosen neighbour.
            self.maze_map[(row + n_row) // 2, (col + n_col) // 2] = PASSAGE
            self.maze_map[n_row, n_col] = PASSAGE
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
