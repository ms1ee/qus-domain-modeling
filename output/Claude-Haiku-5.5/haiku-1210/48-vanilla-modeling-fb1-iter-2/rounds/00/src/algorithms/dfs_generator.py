"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

# Cell-to-cell steps on the matrix (cells live at even indices).
STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


class DFSMazeGenerator:
    """Generates a perfect maze with an explicit DFS memory stack."""

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_map = None
        self.maze_state = None

    def generate(self, rows, cols, start_point):
        """Return a uint8 maze matrix of shape (rows, cols) with 0 paths and 1 walls.

        start_point must be a valid cell position (even row and column).
        """
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        sr, sc = start_point
        self.maze_map[sr, sc] = 0
        self.maze_state[sr, sc] = 1
        self.memory = [(sr, sc)]

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in STEPS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and not self.maze_state[nr, nc]:
                    options.append((nr, nc))
            if not options:
                self.memory.pop()
                continue
            nr, nc = self.rng.choice(options)
            self.maze_map[(r + nr) // 2, (c + nc) // 2] = 0
            self.maze_map[nr, nc] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))
        return self.maze_map
