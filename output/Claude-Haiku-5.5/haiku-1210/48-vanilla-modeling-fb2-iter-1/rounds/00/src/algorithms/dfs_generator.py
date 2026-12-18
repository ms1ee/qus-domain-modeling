"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from common import snap_to_cell, validate_size

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze (acyclic and connected) with randomized DFS.

    The maze of shape (size, size) uses the cell lattice at even indices
    (2i, 2j); odd positions hold passages or walls.
    """

    algorithm = "dfs"

    def __init__(self, size, start_point=None, seed=None):
        self.size = validate_size(size)
        self.cell_count = (self.size + 1) // 2
        point = [0, 0] if start_point is None else start_point
        self.start_point = snap_to_cell(point, self.size, "start_point")
        self.rng = random.Random(seed)
        self.memory = []
        self.maze_map = np.ones((self.size, self.size), dtype=np.uint8)
        self.maze_state = np.zeros((self.cell_count, self.cell_count), dtype=np.uint8)

    def generate(self):
        """Run the DFS generation and return the maze and metadata."""
        began = time.perf_counter()
        cc = self.cell_count
        self.maze_map.fill(1)
        self.maze_state.fill(0)
        self.memory = []

        s_row, s_col = self.start_point[0] // 2, self.start_point[1] // 2
        self.maze_state[s_row, s_col] = 1
        self.maze_map[2 * s_row, 2 * s_col] = 0
        self.memory.append((s_row, s_col))

        while self.memory:
            c_row, c_col = self.memory[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = c_row + d_row, c_col + d_col
                if 0 <= n_row < cc and 0 <= n_col < cc and self.maze_state[n_row, n_col] == 0:
                    candidates.append((n_row, n_col))
            if not candidates:
                self.memory.pop()
                continue
            n_row, n_col = self.rng.choice(candidates)
            self.maze_state[n_row, n_col] = 1
            # Open the passage between the two cells and the target cell itself.
            self.maze_map[c_row + n_row, c_col + n_col] = 0
            self.maze_map[2 * n_row, 2 * n_col] = 0
            self.memory.append((n_row, n_col))

        elapsed = time.perf_counter() - began
        end_point = [2 * (cc - 1), 2 * (cc - 1)]
        return {
            "maze_matrix": self.maze_map.copy(),
            "generation_time": elapsed,
            "start_point": list(self.start_point),
            "end_point": end_point,
        }
