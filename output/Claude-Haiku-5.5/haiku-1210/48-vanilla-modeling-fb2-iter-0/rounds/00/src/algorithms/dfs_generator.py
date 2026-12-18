"""Depth-first search (recursive backtracker) maze generator."""

import random

import numpy as np

from algorithms.common import DIRECTIONS, normalize_point, validate_size


class DFSGenerator:
    """Generates a perfect maze using a DFS with an explicit memory stack.

    Attributes:
        maze_map: uint8 matrix of the maze (0 = path, 1 = wall).
        maze_state: visit status matrix over the cell lattice.
        memory: stack of visited cells used for backtracking.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=(0, 0)):
        """Generate a size x size maze starting from start_point.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 and 1.
        """
        size = validate_size(size)
        start = normalize_point(start_point, "start_point")
        if not (0 <= start[0] < size and 0 <= start[1] < size):
            raise ValueError(f"start_point {start} is out of bounds for size {size}")

        off_r, off_c = start[0] % 2, start[1] % 2
        n_rows = len(range(off_r, size, 2))
        n_cols = len(range(off_c, size, 2))

        self.maze_map = np.ones((size, size), dtype=np.uint8)
        self.maze_state = np.zeros((n_rows, n_cols), dtype=np.uint8)

        si, sj = start[0] // 2, start[1] // 2
        self.maze_state[si, sj] = 1
        self.maze_map[off_r + 2 * si, off_c + 2 * sj] = 0
        self.memory = [(si, sj)]

        while self.memory:
            i, j = self.memory[-1]
            candidates = []
            for di, dj in DIRECTIONS:
                ni, nj = i + di, j + dj
                if 0 <= ni < n_rows and 0 <= nj < n_cols and not self.maze_state[ni, nj]:
                    candidates.append((ni, nj, di, dj))
            if not candidates:
                self.memory.pop()  # backtrack
                continue
            ni, nj, di, dj = self.rng.choice(candidates)
            r, c = off_r + 2 * i, off_c + 2 * j
            self.maze_map[r + di, c + dj] = 0  # carve passage
            self.maze_map[off_r + 2 * ni, off_c + 2 * nj] = 0
            self.maze_state[ni, nj] = 1
            self.memory.append((ni, nj))

        return self.maze_map
