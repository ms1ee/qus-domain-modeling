"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.grid_utils import (
    CELL_DIRECTIONS,
    PATH_VALUE,
    WALL_VALUE,
    cell_dimensions,
    cell_end_point,
    cell_to_matrix,
    normalize_size,
    snap_start_point,
)


def dfs_generate(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with iterative depth-first search.

    Args:
        size: int or (rows, cols) maze dimensions (at least 3).
        start_point: [row, col] requested start; snapped to the nearest passage cell.
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys maze_matrix (uint8, 0=path 1=wall), maze_state (visit
        matrix over logical cells), start_point, end_point, generation_time,
        algorithm and size.

    Raises:
        TypeError / ValueError for invalid size or start_point.
    """
    rows, cols = normalize_size(size)
    start_cell = snap_start_point(start_point, rows, cols)
    cell_rows, cell_cols = cell_dimensions(rows, cols)
    rng = random.Random(seed)

    began = time.perf_counter()
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    memory = [start_cell]  # DFS stack of logical cells
    maze_state[start_cell] = 1
    maze_map[cell_to_matrix(*start_cell)] = PATH_VALUE

    while memory:
        cur_row, cur_col = memory[-1]
        candidates = []
        for d_row, d_col in CELL_DIRECTIONS:
            n_row, n_col = cur_row + d_row, cur_col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and maze_state[n_row, n_col] == 0:
                candidates.append((n_row, n_col))
        if not candidates:
            memory.pop()
            continue
        n_row, n_col = rng.choice(candidates)
        maze_state[n_row, n_col] = 1
        # open the wall between the current cell and the chosen neighbour
        maze_map[cur_row + n_row + 1, cur_col + n_col + 1] = PATH_VALUE
        maze_map[cell_to_matrix(n_row, n_col)] = PATH_VALUE
        memory.append((n_row, n_col))

    elapsed = time.perf_counter() - began
    return {
        "maze_matrix": maze_map,
        "maze_state": maze_state,
        "start_point": list(cell_to_matrix(*start_cell)),
        "end_point": cell_end_point(cell_rows, cell_cols),
        "generation_time": float(elapsed),
        "algorithm": "dfs",
        "size": [rows, cols],
    }
