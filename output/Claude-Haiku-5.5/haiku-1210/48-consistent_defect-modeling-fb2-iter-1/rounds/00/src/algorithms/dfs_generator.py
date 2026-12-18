"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import (
    cell_grid,
    cell_to_matrix,
    check_point,
    check_size,
    snap_to_cell,
)
from config import DEFAULT_DFS_START, DIRECTIONS, PATH_VALUE, WALL_VALUE


class DFSGenerator:
    """Generates acyclic, connected mazes using randomized DFS.

    The maze matrix has shape (rows, cols). Logical cells sit at odd
    matrix coordinates; passages between cells are carved through the
    intermediate positions.
    """

    algorithm_name = "dfs"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_state = None

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns a dict with maze_matrix (uint8), start_point, end_point and
        generation_time (seconds).
        """
        if start_point is None:
            start_point = DEFAULT_DFS_START
        rows, cols = check_size(size)
        start_r, start_c = check_point(start_point, rows, cols, "start_point")
        n, m = cell_grid(rows, cols)

        t0 = time.perf_counter()
        maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        maze[1:2 * n:2, 1:2 * m:2] = PATH_VALUE
        state = np.zeros((rows, cols), dtype=np.uint8)

        si, sj = snap_to_cell(start_r, start_c, n, m)
        sr, sc = cell_to_matrix(si, sj)
        state[sr, sc] = 1
        self.memory = [(sr, sc)]
        self.maze_state = state

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 1 <= nr <= 2 * n - 1 and 1 <= nc <= 2 * m - 1 and state[nr, nc] == 0:
                    options.append((nr, nc, dr, dc))
            if not options:
                self.memory.pop()
                continue
            nr, nc, dr, dc = self.rng.choice(options)
            maze[r + dr, c + dc] = PATH_VALUE
            state[nr, nc] = 1
            self.memory.append((nr, nc))

        elapsed = time.perf_counter() - t0
        end_r, end_c = cell_to_matrix(n - 1, m - 1)
        return {
            "maze_matrix": maze,
            "start_point": [sr, sc],
            "end_point": [end_r, end_c],
            "generation_time": float(elapsed),
        }
