"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import OPEN, WALL, normalize_size, prepare_start

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect mazes with an iterative depth-first search.

    maze_map   : the maze matrix (uint8, 0 = path, 1 = wall)
    maze_state : per-cell visit status (uint8, 1 = visited)
    memory     : DFS stack of cells currently being expanded
    """

    def __init__(self, size, start_point=None, rng=None):
        self.rows, self.cols = normalize_size(size)
        self.size = (self.rows, self.cols)
        self.cell_start, self.start_point = prepare_start(
            self.rows, self.cols, start_point if start_point is not None else [0, 0]
        )
        self.end_point = [self.rows - 2, self.cols - 2]
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []
        self.generation_time = 0.0

    def generate(self):
        """Generate the maze and return a dict with the maze and statistics."""
        started = time.perf_counter()
        cell_rows = (self.rows - 1) // 2
        cell_cols = (self.cols - 1) // 2
        self.maze_map = np.full((self.rows, self.cols), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

        start_r, start_c = self.cell_start
        self.maze_state[start_r, start_c] = 1
        self.maze_map[2 * start_r + 1, 2 * start_c + 1] = OPEN
        self.memory = [(start_r, start_c)]

        while self.memory:
            cur_r, cur_c = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_r, n_c = cur_r + d_row, cur_c + d_col
                if 0 <= n_r < cell_rows and 0 <= n_c < cell_cols and self.maze_state[n_r, n_c] == 0:
                    options.append((n_r, n_c, d_row, d_col))
            if not options:
                self.memory.pop()
                continue
            n_r, n_c, d_row, d_col = options[self.rng.randrange(len(options))]
            self.maze_state[n_r, n_c] = 1
            self.maze_map[2 * cur_r + 1 + d_row, 2 * cur_c + 1 + d_col] = OPEN
            self.maze_map[2 * n_r + 1, 2 * n_c + 1] = OPEN
            self.memory.append((n_r, n_c))

        self.generation_time = time.perf_counter() - started
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": list(self.start_point),
            "end_point": list(self.end_point),
            "generation_time": float(self.generation_time),
        }
