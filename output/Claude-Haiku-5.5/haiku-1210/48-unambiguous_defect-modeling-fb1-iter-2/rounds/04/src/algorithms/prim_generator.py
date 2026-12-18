"""Prim-based maze generator (randomized frontier expansion)."""

import random
import time

import numpy as np

from maze_utils import (find_farthest_point, normalize_point, normalize_size,
                        snap_to_cell)

# Cell-level directions: North, East, South, West.
PRIM_DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))


class PrimGenerator:
    """Generates perfect mazes with a randomized Prim algorithm.

    cell_state : array of shape (cell_rows, cell_cols, 5). Depth index 0 is the
                 visit flag; depth indices 1..4 are wall statuses for
                 N, E, S, W (1 = wall present, 0 = passage open).
    memory     : frontier list of (cell_row, cell_col, direction) candidates.
    """

    ALGORITHM_NAME = "prim"

    def __init__(self):
        self.cell_state = None
        self.memory = []

    @property
    def visit_flags(self):
        """Visit flags view of shape (cell_rows, cell_cols)."""
        return None if self.cell_state is None else self.cell_state[:, :, 0]

    @property
    def wall_status(self):
        """Wall status view of shape (cell_rows, cell_cols, 4)."""
        return None if self.cell_state is None else self.cell_state[:, :, 1:]

    def _mark_visited(self, cell_row, cell_col):
        self.cell_state[cell_row, cell_col, 0] = 1
        n_cell_rows, n_cell_cols = self.cell_state.shape[0], self.cell_state.shape[1]
        for direction, (d_row, d_col) in enumerate(PRIM_DIRECTIONS):
            n_row, n_col = cell_row + d_row, cell_col + d_col
            if 0 <= n_row < n_cell_rows and 0 <= n_col < n_cell_cols:
                if not self.cell_state[n_row, n_col, 0]:
                    self.memory.append((cell_row, cell_col, direction))

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Returns a dict with keys maze_matrix, start_point ([row, col]),
        end_point ([row, col], farthest open cell from the start),
        generation_time (seconds) and algorithm_name.
        """
        shape = normalize_size(size)
        rows, cols = shape
        if start_point is None:
            start_point = (0, 0)
        start = normalize_point(start_point, shape, "start_point")
        snapped = snap_to_cell(start, shape)
        cell_row, cell_col = (snapped[0] - 1) // 2, (snapped[1] - 1) // 2

        n_cell_rows, n_cell_cols = (rows - 1) // 2, (cols - 1) // 2
        rng = random.Random(seed)
        self.cell_state = np.ones((n_cell_rows, n_cell_cols, 5), dtype=np.uint8)
        self.cell_state[:, :, 0] = 0
        self.memory = []

        began = time.perf_counter()
        self._mark_visited(cell_row, cell_col)
        while self.memory:
            index = rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            c_row, c_col, direction = self.memory.pop()
            d_row, d_col = PRIM_DIRECTIONS[direction]
            n_row, n_col = c_row + d_row, c_col + d_col
            if self.cell_state[n_row, n_col, 0]:
                continue
            self.cell_state[c_row, c_col, 1 + direction] = 0
            self.cell_state[n_row, n_col, 1 + (direction + 2) % 4] = 0
            self._mark_visited(n_row, n_col)

        # Convert the wall-status representation into a standard maze matrix.
        maze = np.ones(shape, dtype=np.uint8)
        for i in range(n_cell_rows):
            for j in range(n_cell_cols):
                row, col = 2 * i + 1, 2 * j + 1
                maze[row, col] = 0
                for direction, (d_row, d_col) in enumerate(PRIM_DIRECTIONS):
                    if self.cell_state[i, j, 1 + direction] == 0:
                        maze[row + d_row, col + d_col] = 0
        elapsed = time.perf_counter() - began

        start_cell = (int(snapped[0]), int(snapped[1]))
        end = find_farthest_point(maze, start_cell)
        return {
            "maze_matrix": maze,
            "start_point": [start_cell[0], start_cell[1]],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": float(elapsed),
            "algorithm_name": self.ALGORITHM_NAME,
        }
