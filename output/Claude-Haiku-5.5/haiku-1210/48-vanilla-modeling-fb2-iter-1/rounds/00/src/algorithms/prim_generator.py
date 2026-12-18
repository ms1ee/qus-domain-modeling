"""Prim's algorithm based maze generation."""

import random
import time

import numpy as np

from common import snap_to_cell, validate_size

# (row offset, col offset, own wall index, neighbour's wall index)
# wall indices: 1 = north, 2 = south, 3 = west, 4 = east; index 0 is the visit flag.
DIRECTIONS = ((-1, 0, 1, 2), (1, 0, 2, 1), (0, -1, 3, 4), (0, 1, 4, 3))


class PrimGenerator:
    """Generates a perfect maze with Prim's randomized minimum spanning tree algorithm.

    wall_status has shape (cells, cells, 5): [visited, north, south, west, east],
    where a wall flag of 1 means the wall is closed.
    """

    algorithm = "prim"

    def __init__(self, size, start_point=None, seed=None):
        self.size = validate_size(size)
        self.cell_count = (self.size + 1) // 2
        point = [0, 0] if start_point is None else start_point
        self.start_point = snap_to_cell(point, self.size, "start_point")
        self.rng = random.Random(seed)
        self.memory = []
        self.wall_status = np.zeros((self.cell_count, self.cell_count, 5), dtype=np.uint8)

    def _reset(self):
        self.wall_status[:, :, 0] = 0
        self.wall_status[:, :, 1:5] = 1
        self.memory = []

    def _add_frontier(self, c_row, c_col):
        cc = self.cell_count
        for d_row, d_col, own, opp in DIRECTIONS:
            n_row, n_col = c_row + d_row, c_col + d_col
            if 0 <= n_row < cc and 0 <= n_col < cc and self.wall_status[n_row, n_col, 0] == 0:
                self.memory.append((c_row, c_col, n_row, n_col, own, opp))

    def generate(self):
        """Run Prim generation and convert the wall status to a standard maze matrix."""
        began = time.perf_counter()
        self._reset()
        cc = self.cell_count

        s_row, s_col = self.start_point[0] // 2, self.start_point[1] // 2
        self.wall_status[s_row, s_col, 0] = 1
        self._add_frontier(s_row, s_col)

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            c_row, c_col, n_row, n_col, own, opp = self.memory.pop()
            if self.wall_status[n_row, n_col, 0]:
                continue
            self.wall_status[c_row, c_col, own] = 0
            self.wall_status[n_row, n_col, opp] = 0
            self.wall_status[n_row, n_col, 0] = 1
            self._add_frontier(n_row, n_col)

        maze = np.ones((self.size, self.size), dtype=np.uint8)
        for i in range(cc):
            for j in range(cc):
                maze[2 * i, 2 * j] = 0
                if i + 1 < cc and self.wall_status[i, j, 2] == 0:
                    maze[2 * i + 1, 2 * j] = 0
                if j + 1 < cc and self.wall_status[i, j, 4] == 0:
                    maze[2 * i, 2 * j + 1] = 0

        elapsed = time.perf_counter() - began
        end_point = [2 * (cc - 1), 2 * (cc - 1)]
        return {
            "maze_matrix": maze,
            "generation_time": elapsed,
            "start_point": list(self.start_point),
            "end_point": end_point,
        }
