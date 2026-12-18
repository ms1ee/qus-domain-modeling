"""Prim's algorithm based maze generation."""

import time

import numpy as np

from algorithms.common import (
    build_generation_result,
    generation_failure,
    prepare_generation,
)
from config import DIRECTIONS, OPEN, WALL


def generate_prim(size, start_point=None, seed=None):
    """Generate a perfect maze using randomized Prim's algorithm.

    Args:
        size: int or (rows, cols) maze dimensions.
        start_point: [row, col] starting cell, default [0, 0].
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys maze_matrix (uint8 0/1 array), start_point,
        end_point, generation_time and error (None on success).
    """
    began = time.perf_counter()
    try:
        rows, cols, start, end = prepare_generation(size, start_point)
    except (TypeError, ValueError) as exc:
        return generation_failure(str(exc), time.perf_counter() - began)

    rng = np.random.default_rng(seed)
    # Wall status vector (2D view): 1 = wall, 0 = open.
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    # Visit flags for every cell.
    visited = np.zeros((rows, cols), dtype=bool)
    # memory: list of candidate walls (wall_row, wall_col, cell_row, cell_col).
    memory = []

    def open_frontier(cell):
        row, col = cell
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not visited[n_row, n_col]:
                memory.append((row + d_row, col + d_col, n_row, n_col))

    maze_map[start] = OPEN
    visited[start] = True
    open_frontier(start)

    while memory:
        idx = int(rng.integers(len(memory)))
        w_row, w_col, n_row, n_col = memory[idx]
        memory[idx] = memory[-1]
        memory.pop()
        if visited[n_row, n_col]:
            continue
        maze_map[w_row, w_col] = OPEN  # open the wall
        maze_map[n_row, n_col] = OPEN
        visited[n_row, n_col] = True
        open_frontier((n_row, n_col))

    elapsed = time.perf_counter() - began
    return build_generation_result(maze_map, start, end, elapsed)
