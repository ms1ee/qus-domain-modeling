"""Depth-first (recursive backtracker) maze generation."""

import time

import numpy as np

from algorithms.common import cell_to_matrix, new_maze_matrix, normalize_point, normalize_size
from config import DIRECTIONS, PATH


def generate_dfs_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze using iterative DFS with a backtracking memory stack.

    Returns a dict with maze_matrix (uint8, 0=path, 1=wall), generation_time,
    start_point and end_point (matrix coordinates [row, col]).
    """
    rows, cols = normalize_size(size)
    start_row, start_col = normalize_point(start_point, rows, cols)
    rng = np.random.default_rng(seed)

    t0 = time.perf_counter()
    maze_map = new_maze_matrix(rows, cols)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)  # visit status per cell
    memory = [(start_row, start_col)]
    maze_state[start_row, start_col] = 1
    maze_map[2 * start_row + 1, 2 * start_col + 1] = PATH

    while memory:
        row, col = memory[-1]
        unvisited = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not maze_state[n_row, n_col]:
                unvisited.append((n_row, n_col))
        if not unvisited:
            memory.pop()
            continue
        n_row, n_col = unvisited[int(rng.integers(len(unvisited)))]
        # Carve the wall between the current cell and the chosen neighbour, then the neighbour.
        maze_map[row + n_row + 1, col + n_col + 1] = PATH
        maze_map[2 * n_row + 1, 2 * n_col + 1] = PATH
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))
    elapsed = time.perf_counter() - t0

    return {
        "maze_matrix": maze_map,
        "generation_time": elapsed,
        "start_point": list(cell_to_matrix((start_row, start_col))),
        "end_point": list(cell_to_matrix((rows - 1, cols - 1))),
    }
