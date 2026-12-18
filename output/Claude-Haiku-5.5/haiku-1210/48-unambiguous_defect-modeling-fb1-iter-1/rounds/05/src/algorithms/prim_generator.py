"""Prim's algorithm maze generation."""

import os
import random
import sys
import time
from typing import List, Optional, Tuple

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


class PrimMazeGenerator:
    """Generates perfect mazes with randomized Prim's algorithm.

    ``state`` is a depth-5 vector per cell: [visited, N, S, W, E wall flags].
    ``memory`` is the frontier list of (row, col, direction) wall candidates.
    """

    algorithm_name = "prim"

    def __init__(self, seed: Optional[int] = None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.memory: List[Tuple[int, int, int]] = []
        self.size = None

    def _add_frontier(self, ci: int, cj: int, cell_rows: int, cell_cols: int) -> None:
        for k, (d_row, d_col) in enumerate(DIRECTIONS):
            n_i, n_j = ci + d_row, cj + d_col
            if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols:
                self.memory.append((ci, cj, k))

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

        s_i, s_j = snap_to_cell(start, cell_rows, cell_cols)
        state[s_i, s_j, 0] = 1
        self.memory = []
        self._add_frontier(s_i, s_j, cell_rows, cell_cols)
        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            c_i, c_j, k = self.memory.pop()
            d_row, d_col = DIRECTIONS[k]
            n_i, n_j = c_i + d_row, c_j + d_col
            if state[n_i, n_j, 0]:
                continue
            state[c_i, c_j, 1 + k] = 0
            state[n_i, n_j, 1 + OPPOSITE_INDEX[k]] = 0
            state[n_i, n_j, 0] = 1
            self._add_frontier(n_i, n_j, cell_rows, cell_cols)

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
