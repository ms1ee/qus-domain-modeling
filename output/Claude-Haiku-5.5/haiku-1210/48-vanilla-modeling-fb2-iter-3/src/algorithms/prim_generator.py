"""Prim-style randomized maze generation."""

import random
import time

import numpy as np

from algorithms.common import resolve_generation_start

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates a perfect maze by growing a spanning tree with Prim's algorithm.

    `wall_status` is the wall matrix (1 = wall, 0 = open) and `visit_flags`
    marks visited cells. `memory` holds candidate wall openings (from, to).
    """

    def __init__(self):
        self.wall_status = None
        self.visit_flags = None
        self.memory = []

    def _frontier(self, cell, size):
        row, col = cell
        result = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < size and 0 <= n_col < size and self.visit_flags[n_row, n_col] == 0:
                result.append((cell, (n_row, n_col)))
        return result

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze of odd side length `size`.

        Returns (wall_status, generation_time) where wall_status is a uint8 matrix.
        """
        rng = rng if rng is not None else random.Random()
        start = resolve_generation_start(start_point, size)
        began = time.perf_counter()

        self.wall_status = np.ones((size, size), dtype=np.uint8)
        self.visit_flags = np.zeros((size, size), dtype=np.uint8)
        self.memory = []

        s_row, s_col = start
        self.visit_flags[s_row, s_col] = 1
        self.wall_status[s_row, s_col] = 0
        self.memory.extend(self._frontier(start, size))

        while self.memory:
            index = rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            source, target = self.memory.pop()
            if self.visit_flags[target[0], target[1]]:
                continue
            wall_row = (source[0] + target[0]) // 2
            wall_col = (source[1] + target[1]) // 2
            self.wall_status[wall_row, wall_col] = 0
            self.visit_flags[target[0], target[1]] = 1
            self.wall_status[target[0], target[1]] = 0
            self.memory.extend(self._frontier(target, size))

        elapsed = time.perf_counter() - began
        return self.wall_status.copy(), elapsed
