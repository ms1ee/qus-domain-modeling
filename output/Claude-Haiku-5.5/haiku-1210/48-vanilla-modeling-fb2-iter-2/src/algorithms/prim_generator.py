"""Prim-style maze generation based on frontier walls."""

import random
import time

import numpy as np

from algorithms.common import (
    build_generation_result,
    cell_count,
    last_cell_index,
    validate_generation_request,
)


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm.

    wall_status has shape (cells, cells, 5). Channel 0 is the visit flag;
    channels 1..4 are the wall flags for the north, south, west and east
    sides of each cell (1 = wall present, 0 = opened).
    """

    algorithm_name = "prim"
    NORTH, SOUTH, WEST, EAST = 1, 2, 3, 4
    DIRECTION_OFFSETS = {1: (-1, 0), 2: (1, 0), 3: (0, -1), 4: (0, 1)}
    OPPOSITE = {1: 2, 2: 1, 3: 4, 4: 3}

    def __init__(self):
        self.memory = []
        self.wall_status = None

    def _add_frontier(self, cell, cells):
        """Record all walls of cell as candidate openings."""
        c_row, c_col = cell
        for direction, (d_row, d_col) in self.DIRECTION_OFFSETS.items():
            n_row, n_col = c_row + d_row, c_col + d_col
            if 0 <= n_row < cells and 0 <= n_col < cells:
                self.memory.append((c_row, c_col, direction))

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze of shape (size, size).

        Raises ValueError for invalid size or start point.
        """
        size, start, error = validate_generation_request(size, start_point)
        if error is not None:
            raise ValueError(error)

        rng = random.Random(seed)
        cells = cell_count(size)
        last = last_cell_index(size)

        began = time.perf_counter()
        self.wall_status = np.zeros((cells, cells, 5), dtype=np.uint8)
        self.wall_status[:, :, 1:] = 1

        start_cell = ((start[0] - 1) // 2, (start[1] - 1) // 2)
        self.wall_status[start_cell[0], start_cell[1], 0] = 1
        self.memory = []
        self._add_frontier(start_cell, cells)

        while self.memory:
            idx = rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            c_row, c_col, direction = self.memory.pop()
            d_row, d_col = self.DIRECTION_OFFSETS[direction]
            n_row, n_col = c_row + d_row, c_col + d_col
            if self.wall_status[n_row, n_col, 0]:
                continue  # neighbour already in the maze
            self.wall_status[c_row, c_col, direction] = 0
            self.wall_status[n_row, n_col, self.OPPOSITE[direction]] = 0
            self.wall_status[n_row, n_col, 0] = 1
            self._add_frontier((n_row, n_col), cells)

        # Convert the wall status matrix into the standard maze format
        maze = np.ones((size, size), dtype=np.uint8)
        for i in range(cells):
            for j in range(cells):
                maze[2 * i + 1, 2 * j + 1] = 0
                for direction, (d_row, d_col) in self.DIRECTION_OFFSETS.items():
                    if self.wall_status[i, j, direction] == 0:
                        maze[2 * i + 1 + d_row, 2 * j + 1 + d_col] = 0
        elapsed = time.perf_counter() - began

        return build_generation_result(
            self.algorithm_name, maze, start, (last, last), elapsed
        )
