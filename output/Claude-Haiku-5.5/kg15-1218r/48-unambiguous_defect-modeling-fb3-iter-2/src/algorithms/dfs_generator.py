"""Depth-first (recursive backtracker) maze generation.

The maze is a grid of `size` x `size` logical cells. The returned matrix has
shape (2*size+1, 2*size+1): cells sit at odd indices and passages/walls
between cells sit at even indices. Values are 0 (path) and 1 (wall).
"""

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze with an explicit DFS stack."""

    def __init__(self, size, start_point=(0, 0), seed=None):
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)) or size <= 0:
            raise ValueError("size must be a positive integer")
        self.size = int(size)
        if len(start_point) != 2:
            raise ValueError("start_point must contain two coordinates")
        self.start_point = (int(start_point[0]), int(start_point[1]))
        if not (0 <= self.start_point[0] < self.size and 0 <= self.start_point[1] < self.size):
            raise ValueError("start_point is out of bounds for the maze size")
        self.rng = np.random.default_rng(seed)
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self):
        """Generate and return the maze matrix (uint8, values 0 and 1)."""
        n = self.size
        self.maze_map = np.ones((2 * n + 1, 2 * n + 1), dtype=np.uint8)
        self.maze_state = np.zeros((n, n), dtype=np.uint8)
        self.memory = []

        start_row, start_col = self.start_point
        self.maze_state[start_row, start_col] = 1
        self.maze_map[2 * start_row + 1, 2 * start_col + 1] = 0
        self.memory.append((start_row, start_col))

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < n and 0 <= n_col < n and self.maze_state[n_row, n_col] == 0:
                    options.append((n_row, n_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col = options[int(self.rng.integers(len(options)))]
            # Open the wall between the two cells and the target cell itself.
            self.maze_map[row + n_row + 1, col + n_col + 1] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map
