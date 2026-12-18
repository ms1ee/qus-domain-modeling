"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from algorithms.base import OPEN, WALL, normalize_point, normalize_size, snap_to_cell


class DFSGenerator:
    """Carves a perfect maze with an explicit DFS stack stored in ``memory``.

    maze_map:   the maze itself (1 = wall, 0 = passage)
    maze_state: visit status of each passage cell (0 = unvisited, 1 = visited)
    memory:     DFS stack of matrix coordinates
    """

    algorithm_name = "dfs"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []
        self.start_point = None

    def generate(self, size, start_point=(0, 0)) -> np.ndarray:
        rows, cols = normalize_size(size)
        start = snap_to_cell((rows, cols), normalize_point(start_point, (rows, cols)))
        self.start_point = start

        self.maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)

        self._carve(start)
        self.memory = [start]
        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                nr, nc = r + dr, c + dc
                if 1 <= nr <= rows - 2 and 1 <= nc <= cols - 2 and self.maze_state[nr, nc] == 0:
                    options.append((nr, nc, dr // 2, dc // 2))
            if options:
                nr, nc, half_r, half_c = self.rng.choice(options)
                self.maze_map[r + half_r, c + half_c] = OPEN
                self._carve((nr, nc))
                self.memory.append((nr, nc))
            else:
                self.memory.pop()
        return self.maze_map

    def _carve(self, cell):
        self.maze_map[cell[0], cell[1]] = OPEN
        self.maze_state[cell[0], cell[1]] = 1
