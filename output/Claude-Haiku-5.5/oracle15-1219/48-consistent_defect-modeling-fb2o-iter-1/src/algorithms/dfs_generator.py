"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import DIRECTIONS, cell_to_matrix, validate_cell_start, validate_size
from config import DEFAULT_CONFIG


class DFSGenerator:
    """Generate perfect mazes with a randomized depth-first search.

    The maze has (2*size+1) x (2*size+1) cells. Cells sit at odd indices and
    passages are carved through the walls between neighbouring cells.
    """

    name = "dfs"

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            size: number of cells per side (positive integer).
            start_point: starting cell [row, col]; defaults to config value.
            seed: optional random seed for reproducibility.

        Returns:
            dict with maze_matrix (uint8), generation_time, start_point and
            end_point (both in matrix coordinates).
        """
        began = time.perf_counter()
        cells = validate_size(size)
        if start_point is None:
            start_point = DEFAULT_CONFIG.default_start_dfs
        start = validate_cell_start(start_point, cells)
        rng = random.Random(seed)

        dim = 2 * cells + 1
        self.maze_map = np.ones((dim, dim), dtype=np.uint8)
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)
        self.memory = [start]
        self.maze_state[start] = 1
        self.maze_map[cell_to_matrix(start)] = 0

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < cells and 0 <= n_col < cells and self.maze_state[n_row, n_col] == 0:
                    options.append((n_row, n_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col = rng.choice(options)
            self.maze_state[n_row, n_col] = 1
            self.maze_map[2 * row + 1 + (n_row - row), 2 * col + 1 + (n_col - col)] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.memory.append((n_row, n_col))

        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": self.maze_map.copy(),
            "generation_time": float(elapsed),
            "start_point": list(cell_to_matrix(start)),
            "end_point": [dim - 2, dim - 2],
        }
