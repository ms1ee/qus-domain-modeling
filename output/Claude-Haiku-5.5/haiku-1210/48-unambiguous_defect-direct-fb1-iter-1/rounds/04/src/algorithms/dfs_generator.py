"""Depth-first search (recursive backtracker) maze generator."""

import random
import time

import numpy as np

from .common import (
    DIRECTIONS,
    PATH_VALUE,
    WALL_VALUE,
    build_generation_result,
    cell_grid_shape,
    normalize_size,
    resolve_start,
)


def generate_dfs_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with iterative DFS.

    maze_map   -- wall/path matrix (uint8, values 0 and 1), shape (2*cell_rows+1, 2*cell_cols+1)
    maze_state -- visit flags for logical cells
    memory     -- DFS stack of visited cells used to backtrack

    Returns a dict with maze_matrix, start_point, end_point, generation_time, etc.
    """
    rows, cols = normalize_size(size)
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    start_row, start_col, start_matrix = resolve_start(start_point, rows, cols, cell_rows, cell_cols)
    rng = random.Random(seed)

    began = time.perf_counter()
    maze_map = np.full((2 * cell_rows + 1, 2 * cell_cols + 1), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    maze_state[start_row, start_col] = 1
    maze_map[2 * start_row + 1, 2 * start_col + 1] = PATH_VALUE
    memory = [(start_row, start_col)]

    while memory:
        row, col = memory[-1]
        candidates = []
        for dr, dc in DIRECTIONS:
            nr, nc = row + dr, col + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and maze_state[nr, nc] == 0:
                candidates.append((nr, nc))
        if not candidates:
            memory.pop()
            continue
        nr, nc = rng.choice(candidates)
        maze_state[nr, nc] = 1
        maze_map[row + nr + 1, col + nc + 1] = PATH_VALUE
        maze_map[2 * nr + 1, 2 * nc + 1] = PATH_VALUE
        memory.append((nr, nc))

    elapsed = time.perf_counter() - began
    return build_generation_result(maze_map, rows, cols, start_matrix, "dfs", elapsed)
