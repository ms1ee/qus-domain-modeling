"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    build_generation_result,
    cell_count,
    last_cell_index,
    validate_generation_request,
)


class DFSGenerator:
    """Generates perfect mazes with randomized depth-first search."""

    algorithm_name = "dfs"

    def __init__(self):
        self.memory = []
        self.maze_map = None
        self.maze_state = None

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze of shape (size, size).

        Raises ValueError for invalid size or start point.
        Returns a dict with maze_matrix (uint8, values 0/1), start_point,
        end_point and generation_time.
        """
        size, start, error = validate_generation_request(size, start_point)
        if error is not None:
            raise ValueError(error)

        rng = random.Random(seed)
        cells = cell_count(size)
        last = last_cell_index(size)

        began = time.perf_counter()
        # maze_map: the maze shape (1 = wall, 0 = path)
        self.maze_map = np.ones((size, size), dtype=np.uint8)
        # maze_state: visit status of each logical cell
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)

        start_cell = ((start[0] - 1) // 2, (start[1] - 1) // 2)
        self.maze_state[start_cell] = 1
        self.maze_map[start[0], start[1]] = 0
        self.memory = [start_cell]

        while self.memory:
            c_row, c_col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = c_row + d_row, c_col + d_col
                if (0 <= n_row < cells and 0 <= n_col < cells
                        and self.maze_state[n_row, n_col] == 0):
                    options.append((n_row, n_col))
            if not options:
                self.memory.pop()  # backtrack
                continue
            n_row, n_col = rng.choice(options)
            # carve the wall between the two cells and the neighbour cell
            self.maze_map[c_row + n_row + 1, c_col + n_col + 1] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        elapsed = time.perf_counter() - began
        return build_generation_result(
            self.algorithm_name, self.maze_map.copy(), start, (last, last), elapsed
        )
