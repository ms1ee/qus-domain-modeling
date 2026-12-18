"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from algorithms.common import CELL_DIRECTIONS, cell_grid_shape, normalize_size, snap_start
from config import DEFAULT_START_POINT


def generate_dfs_maze(size, start_point=None, seed=None):
    """Generate a perfect (acyclic, connected) maze using DFS.

    Args:
        size: int or (rows, cols) matrix shape.
        start_point: [row, col] carving start (default [0, 0], snapped to the
            nearest passage cell).
        seed: optional random seed for reproducibility.

    Returns:
        (maze_matrix, start_point) where maze_matrix is a uint8 array of 0/1 and
        start_point is the actual [row, col] starting coordinate used.
    """
    rows, cols = normalize_size(size)
    start_row, start_col = snap_start(
        DEFAULT_START_POINT if start_point is None else start_point, rows, cols
    )
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    rng = random.Random(seed)

    maze_map = np.ones((rows, cols), dtype=np.uint8)          # maze shape
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)  # visit status

    start_cell = ((start_row - 1) // 2, (start_col - 1) // 2)
    maze_state[start_cell] = 1
    maze_map[2 * start_cell[0] + 1, 2 * start_cell[1] + 1] = 0

    memory = [start_cell]
    while memory:
        ci, cj = memory[-1]
        options = []
        for d_row, d_col in CELL_DIRECTIONS:
            n_i, n_j = ci + d_row, cj + d_col
            if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and not maze_state[n_i, n_j]:
                options.append((d_row, d_col))
        if not options:
            memory.pop()  # backtrack
            continue
        d_row, d_col = rng.choice(options)
        n_i, n_j = ci + d_row, cj + d_col
        maze_state[n_i, n_j] = 1
        # Open the passage between the two cells and the new cell itself.
        maze_map[2 * ci + 1 + d_row, 2 * cj + 1 + d_col] = 0
        maze_map[2 * n_i + 1, 2 * n_j + 1] = 0
        memory.append((n_i, n_j))

    return maze_map, [start_row, start_col]
