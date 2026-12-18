"""Prim's algorithm based maze generation."""

import random
import time

import numpy as np

from algorithms.common import OPEN, WALL, normalize_size, prepare_start

# Direction order: up, down, left, right. Opposite direction is index ^ 1.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm.

    cell_vector : array of shape (cell_rows, cell_cols, 5). Depth index 0 is
                  the visit flag, depth indices 1..4 are wall statuses
                  (1 = wall present) for up, down, left and right.
    visit_flags : view of cell_vector[:, :, 0]
    wall_status : view of cell_vector[:, :, 1:]
    memory      : frontier list of (row, col, direction) candidate edges
    """

    def __init__(self, size, start_point=None, rng=None):
        self.rows, self.cols = normalize_size(size)
        self.size = (self.rows, self.cols)
        self.cell_start, self.start_point = prepare_start(
            self.rows, self.cols, start_point if start_point is not None else [0, 0]
        )
        self.end_point = [self.rows - 2, self.cols - 2]
        self.rng = rng if rng is not None else random.Random()
        self.cell_vector = None
        self.visit_flags = None
        self.wall_status = None
        self.memory = []
        self.generation_time = 0.0

    def _visit(self, row, col):
        self.visit_flags[row, col] = 1
        for direction in range(len(DIRECTIONS)):
            self.memory.append((row, col, direction))

    def generate(self):
        """Generate the maze and return a dict with the maze and statistics."""
        started = time.perf_counter()
        cell_rows = (self.rows - 1) // 2
        cell_cols = (self.cols - 1) // 2
        self.cell_vector = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
        self.cell_vector[:, :, 1:] = 1
        self.visit_flags = self.cell_vector[:, :, 0]
        self.wall_status = self.cell_vector[:, :, 1:]
        self.memory = []

        start_r, start_c = self.cell_start
        self._visit(start_r, start_c)
        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            cur_r, cur_c, direction = self.memory.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_r, n_c = cur_r + d_row, cur_c + d_col
            if not (0 <= n_r < cell_rows and 0 <= n_c < cell_cols):
                continue
            if self.visit_flags[n_r, n_c]:
                continue
            self.wall_status[cur_r, cur_c, direction] = 0
            self.wall_status[n_r, n_c, direction ^ 1] = 0
            self._visit(n_r, n_c)

        maze = self._to_maze_matrix()
        self.generation_time = time.perf_counter() - started
        return {
            "maze_matrix": maze,
            "start_point": list(self.start_point),
            "end_point": list(self.end_point),
            "generation_time": float(self.generation_time),
        }

    def _to_maze_matrix(self):
        """Convert the wall status vectors into a standard 0/1 maze matrix."""
        cell_rows, cell_cols = self.visit_flags.shape
        maze = np.full((self.rows, self.cols), WALL, dtype=np.uint8)
        for r in range(cell_rows):
            for c in range(cell_cols):
                maze[2 * r + 1, 2 * c + 1] = OPEN
                if self.wall_status[r, c, 1] == 0 and r + 1 < cell_rows:
                    maze[2 * r + 2, 2 * c + 1] = OPEN
                if self.wall_status[r, c, 3] == 0 and c + 1 < cell_cols:
                    maze[2 * r + 1, 2 * c + 2] = OPEN
        return maze
