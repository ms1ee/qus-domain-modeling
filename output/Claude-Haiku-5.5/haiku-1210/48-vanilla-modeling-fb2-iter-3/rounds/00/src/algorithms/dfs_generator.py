"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import resolve_generation_start

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze with randomized depth-first search.

    Cells sit on even coordinates; odd coordinates are walls or passages.
    """

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze of odd side length `size`.

        Returns (maze_map, generation_time) where maze_map is a uint8 matrix.
        """
        rng = rng if rng is not None else random.Random()
        start = resolve_generation_start(start_point, size)
        began = time.perf_counter()

        self.maze_map = np.ones((size, size), dtype=np.uint8)
        self.maze_state = np.zeros((size, size), dtype=np.uint8)
        self.memory = []

        row, col = start
        self.maze_map[row, col] = 0
        self.maze_state[row, col] = 1
        self.memory.append(start)

        while self.memory:
            row, col = self.memory[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if 0 <= n_row < size and 0 <= n_col < size and self.maze_state[n_row, n_col] == 0:
                    candidates.append((d_row, d_col))
            if not candidates:
                self.memory.pop()
                continue
            d_row, d_col = rng.choice(candidates)
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            self.maze_map[row + d_row, col + d_col] = 0
            self.maze_map[n_row, n_col] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        elapsed = time.perf_counter() - began
        return self.maze_map.copy(), elapsed
