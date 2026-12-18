"""Depth-first (recursive backtracker) maze generation."""

import os
import random
import sys
import time
from typing import Optional

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import DEFAULT_START_POINT  # noqa: E402
from algorithms.common import (  # noqa: E402
    DIRECTIONS,
    OPPOSITE_INDEX,
    cell_grid_shape,
    choose_end_point,
    ensure_open_start,
    new_cell_state,
    normalize_point,
    snap_to_cell,
    validate_size,
    walls_to_maze,
)


class DFSMazeGenerator:
    """Generates perfect mazes with an iterative depth-first search.

    ``memory`` is the DFS stack of cells. ``state`` (the visit/wall matrix)
    tracks visited flags and wall statuses of every logical cell.
    """

    algorithm_name = "dfs"

    def __init__(self, seed: Optional[int] = None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.memory = []
        self.size = None

    def generate(self, size, start_point=None) -> dict:
        """Generate a maze.

        Args:
            size: Int or (rows, cols) pair of positive integers.
            start_point: [row, col] starting point inside the maze.

        Returns:
            Dict with maze_matrix (uint8), generation_time, start_point, end_point.
            The returned start_point is the requested one (always open).
        """
        rows, cols = validate_size(size)
        self.size = (rows, cols)
        if start_point is None:
            start_point = DEFAULT_START_POINT
        start = normalize_point(start_point, rows, cols, "start_point")

        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        state = new_cell_state(cell_rows, cell_cols)
        begin = time.perf_counter()

        ci, cj = snap_to_cell(start, cell_rows, cell_cols)
        state[ci, cj, 0] = 1
        self.memory = [(ci, cj)]
        while self.memory:
            cur_i, cur_j = self.memory[-1]
            options = []
            for k, (d_row, d_col) in enumerate(DIRECTIONS):
                n_i, n_j = cur_i + d_row, cur_j + d_col
                if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and state[n_i, n_j, 0] == 0:
                    options.append(k)
            if not options:
                self.memory.pop()
                continue
            k = self.rng.choice(options)
            d_row, d_col = DIRECTIONS[k]
            n_i, n_j = cur_i + d_row, cur_j + d_col
            state[cur_i, cur_j, 1 + k] = 0
            state[n_i, n_j, 1 + OPPOSITE_INDEX[k]] = 0
            state[n_i, n_j, 0] = 1
            self.memory.append((n_i, n_j))

        maze = walls_to_maze(state, rows, cols)
        ensure_open_start(maze, start)
        elapsed = time.perf_counter() - begin
        end_matrix = choose_end_point(maze, start)
        return {
            "maze_matrix": maze,
            "generation_time": float(elapsed),
            "start_point": [start[0], start[1]],
            "end_point": end_matrix,
        }
