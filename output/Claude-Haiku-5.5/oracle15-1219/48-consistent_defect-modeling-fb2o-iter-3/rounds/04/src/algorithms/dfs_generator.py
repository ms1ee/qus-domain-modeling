"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random

import numpy as np

from algorithms.common import PATH_VALUE, WALL_VALUE, parse_point

_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generate perfect mazes with an iterative depth-first search.

    The cell lattice is anchored at the requested start point: cells share the
    start's row and column parity, so the start is always a cell and is never
    moved. Passages lie between lattice cells two steps apart.

    Attributes:
        maze_map: uint8 matrix (0 = path, 1 = wall).
        maze_state: uint8 visit-status matrix (1 = visited cell).
        memory: DFS stack of visited cells still being expanded.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None):
        """Generate a maze of shape size starting the DFS at start_point.

        Returns (maze_matrix, start_cell); start_cell equals the requested start.
        """
        rows, cols = int(size[0]), int(size[1])
        if rows < 1 or cols < 1:
            raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
        if start_point is None:
            start_point = [0, 0]
        s_row, s_col = parse_point(start_point, (rows, cols), "start_point")

        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.maze_map[s_row, s_col] = PATH_VALUE
        self.maze_state[s_row, s_col] = 1
        self.memory = [(s_row, s_col)]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in _STEPS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and self.maze_state[n_row, n_col] == 0:
                    options.append((n_row, n_col, d_row, d_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col, d_row, d_col = self.rng.choice(options)
            self.maze_map[row + d_row, col + d_col] = PATH_VALUE
            self.maze_map[n_row, n_col] = PATH_VALUE
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map, (s_row, s_col)
