"""Prim's algorithm maze generator using a per-cell vector grid."""

import time

import numpy as np

from algorithms.common import farthest_open_cell, normalize_point

# direction index -> (d_row, d_col); index 0 up, 1 down, 2 left, 3 right
_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_OPPOSITE = {0: 1, 1: 0, 2: 3, 3: 2}


class PrimGenerator:
    """Generates a perfect maze with randomized Prim's algorithm.

    Each cell is described by a vector of depth 5:
        index 0: visit flag (1 when visited)
        index 1..4: wall status up, down, left, right (1 = wall present)
    """

    DEPTH = 5

    def __init__(self, size, start_point=None, rng=None):
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise ValueError("size must be an integer")
        if size <= 0:
            raise ValueError("size must be a positive integer")
        self.size = int(size)
        if start_point is None:
            start_point = [0, 0]
        start = normalize_point(start_point, "start_point")
        if not (0 <= start[0] < self.size and 0 <= start[1] < self.size):
            raise ValueError(
                f"start_point {start} is out of bounds for a maze of {self.size} cells per side"
            )
        self.start_point = start
        self.rng = rng if rng is not None else np.random.default_rng()
        self.vector_grid = np.zeros((self.size, self.size, self.DEPTH), dtype=np.uint8)
        self.vector_grid[:, :, 1:] = 1
        self.memory = []

    @property
    def visit_flags(self):
        """Visit flags matrix of shape (size, size)."""
        return self.vector_grid[:, :, 0]

    @property
    def wall_status(self):
        """Wall status array of shape (size, size, 4)."""
        return self.vector_grid[:, :, 1:]

    def _add_frontier(self, row, col, frontier):
        n = self.size
        for d, (d_row, d_col) in enumerate(_DIRS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < n and 0 <= n_col < n and not self.vector_grid[n_row, n_col, 0]:
                frontier.append((row, col, d))

    def generate(self):
        """Generate the maze.

        Returns a dict with maze_matrix, start_point, end_point and generation_time.
        """
        began = time.perf_counter()
        s_row, s_col = self.start_point
        self.vector_grid[s_row, s_col, 0] = 1
        self.memory.append(("visit", (s_row, s_col)))
        frontier = []
        self._add_frontier(s_row, s_col, frontier)

        while frontier:
            idx = int(self.rng.integers(len(frontier)))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            row, col, d = frontier.pop()
            n_row, n_col = row + _DIRS[d][0], col + _DIRS[d][1]
            if self.vector_grid[n_row, n_col, 0]:
                continue
            self.vector_grid[row, col, 1 + d] = 0
            self.vector_grid[n_row, n_col, 1 + _OPPOSITE[d]] = 0
            self.vector_grid[n_row, n_col, 0] = 1
            self.memory.append(("carve", (row, col), (n_row, n_col)))
            self._add_frontier(n_row, n_col, frontier)

        maze = self._to_maze_matrix()
        entrance = [2 * s_row + 1, 2 * s_col + 1]
        exit_point = farthest_open_cell(maze, entrance)
        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze,
            "start_point": entrance,
            "end_point": exit_point,
            "generation_time": elapsed,
        }

    def _to_maze_matrix(self):
        """Convert the wall status grid into the standard (2n+1) maze matrix."""
        n = self.size
        maze = np.ones((2 * n + 1, 2 * n + 1), dtype=np.uint8)
        for row in range(n):
            for col in range(n):
                maze[2 * row + 1, 2 * col + 1] = 0
                for d, (d_row, d_col) in enumerate(_DIRS):
                    if self.vector_grid[row, col, 1 + d] == 0:
                        maze[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
        return maze
