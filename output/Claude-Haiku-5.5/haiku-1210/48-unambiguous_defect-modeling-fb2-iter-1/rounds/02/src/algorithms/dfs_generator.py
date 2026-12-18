"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from .base_generator import BaseGenerator, cell_grid_shape
from .common import DIRECTIONS


class DFSGenerator(BaseGenerator):
    """Generates perfect mazes with an iterative randomized DFS.

    Attributes:
        maze_map: uint8 matrix of the maze (1 = wall, 0 = path).
        maze_state: uint8 cell-grid matrix of visit status (1 = visited).
        memory: stack of visited cells used as DFS state.
    """

    algorithm_name = "dfs"

    def __init__(self, rng=None):
        super().__init__(rng)
        self.maze_map = None
        self.maze_state = None

    def generate_maze(self, rows, cols, start_cell):
        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

        sr, sc = start_cell
        self.maze_state[sr, sc] = 1
        self.maze_map[2 * sr, 2 * sc] = 0
        self.memory = [(sr, sc)]

        while self.memory:
            cr, cc = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and self.maze_state[nr, nc] == 0:
                    options.append((nr, nc))
            if not options:
                self.memory.pop()
                continue
            nr, nc = options[int(self.rng.integers(len(options)))]
            self.maze_state[nr, nc] = 1
            self.maze_map[2 * nr, 2 * nc] = 0
            # Open the passage between the two cells (midpoint in matrix coordinates).
            self.maze_map[cr + nr, cc + nc] = 0
            self.memory.append((nr, nc))

        return self.maze_map.copy()
