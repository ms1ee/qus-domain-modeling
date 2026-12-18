"""Depth-first (recursive backtracker) maze generation."""

import time

import numpy as np

from algorithms.common import (
    build_generation_result,
    generation_failure,
    prepare_generation,
)
from config import DIRECTIONS, OPEN, WALL


def generate_dfs(size, start_point=None, seed=None):
    """Generate a perfect maze using randomized depth-first search.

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
    # maze_map: the maze itself (1 = wall, 0 = open).
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    # maze_state: visit status of each cell.
    maze_state = np.zeros((rows, cols), dtype=bool)

    maze_map[start] = OPEN
    maze_state[start] = True
    # memory: DFS stack of visited cells used for backtracking.
    memory = [start]

    while memory:
        row, col = memory[-1]
        options = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not maze_state[n_row, n_col]:
                options.append((d_row, d_col))
        if not options:
            memory.pop()
            continue
        d_row, d_col = options[int(rng.integers(len(options)))]
        n_row, n_col = row + 2 * d_row, col + 2 * d_col
        maze_map[row + d_row, col + d_col] = OPEN  # knock down the wall between cells
        maze_map[n_row, n_col] = OPEN
        maze_state[n_row, n_col] = True
        memory.append((n_row, n_col))

    elapsed = time.perf_counter() - began
    return build_generation_result(maze_map, start, end, elapsed)
