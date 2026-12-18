"""Prim's algorithm maze generation.

A wall-status array records, for every logical cell, which of its four
walls (N, E, S, W) are still present. The cell vector records per-cell
information as lists of depth 5:
    [row, col, visited_flag, open_passages, frontier_edges_added]
The wall-status matrix is then converted to the standard maze format.
"""

import numpy as np

# Directions: 0=N, 1=E, 2=S, 3=W
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))


class PrimGenerator:
    """Generates a perfect maze using randomised Prim's algorithm."""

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
        self.cell_vector = []
        self.wall_status = None
        self.memory = []
        self.maze_map = None

    def _cell(self, row, col):
        return self.cell_vector[row * self.size + col]

    def _visit(self, row, col):
        """Mark a cell visited and push its frontier edges to memory."""
        n = self.size
        entry = self._cell(row, col)
        entry[2] = 1
        added = 0
        for direction, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < n and 0 <= n_col < n and not self._cell(n_row, n_col)[2]:
                self.memory.append((row, col, direction))
                added += 1
        entry[4] = added

    def generate(self):
        """Generate and return the maze matrix (uint8, values 0 and 1)."""
        n = self.size
        self.cell_vector = [[r, c, 0, 0, 0] for r in range(n) for c in range(n)]
        self.wall_status = np.ones((n, n, 4), dtype=np.uint8)
        self.memory = []

        self._visit(*self.start_point)
        while self.memory:
            index = int(self.rng.integers(len(self.memory)))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            row, col, direction = self.memory.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_row, n_col = row + d_row, col + d_col
            if not (0 <= n_row < n and 0 <= n_col < n):
                continue
            if self._cell(n_row, n_col)[2]:
                continue
            self.wall_status[row, col, direction] = 0
            self.wall_status[n_row, n_col, (direction + 2) % 4] = 0
            self._cell(row, col)[3] += 1
            self._cell(n_row, n_col)[3] += 1
            self._visit(n_row, n_col)

        self.maze_map = self._to_maze()
        return self.maze_map

    def _to_maze(self):
        """Convert the wall-status matrix into the standard maze matrix."""
        n = self.size
        maze = np.ones((2 * n + 1, 2 * n + 1), dtype=np.uint8)
        for row in range(n):
            for col in range(n):
                maze[2 * row + 1, 2 * col + 1] = 0
                for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                    if self.wall_status[row, col, direction] == 0:
                        maze[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
        return maze
