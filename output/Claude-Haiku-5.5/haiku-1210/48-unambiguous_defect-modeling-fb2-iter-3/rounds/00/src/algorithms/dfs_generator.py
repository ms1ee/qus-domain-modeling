"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from utils.grid_utils import validate_cell_point, validate_size

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze by randomized depth-first carving.

    Attributes:
        size: Number of cells per side.
        start_point: Starting cell [row, col] in cell coordinates.
        maze_map: (2*size+1) x (2*size+1) uint8 matrix, 0 = path, 1 = wall.
        maze_state: size x size visit-status matrix (1 = visited).
        memory: Stack of cells used for backtracking.
    """

    name = "dfs"

    def __init__(self, size, start_point=(0, 0), seed=None):
        self.size = validate_size(size)
        self.start_point = validate_cell_point(start_point, self.size, "start_point")
        self.rng = random.Random(seed)
        matrix_side = 2 * self.size + 1
        self.maze_map = np.ones((matrix_side, matrix_side), dtype=np.uint8)
        self.maze_state = np.zeros((self.size, self.size), dtype=np.uint8)
        self.memory = []

    def generate(self):
        """Carve the maze and return the maze matrix."""
        n = self.size
        sr, sc = self.start_point
        self.maze_map[2 * sr + 1, 2 * sc + 1] = 0
        self.maze_state[sr, sc] = 1
        self.memory = [(sr, sc)]
        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < n and 0 <= nc < n and self.maze_state[nr, nc] == 0:
                    options.append((dr, dc, nr, nc))
            if not options:
                self.memory.pop()
                continue
            dr, dc, nr, nc = self.rng.choice(options)
            self.maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
            self.maze_map[2 * nr + 1, 2 * nc + 1] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))
        return self.maze_map.copy()
