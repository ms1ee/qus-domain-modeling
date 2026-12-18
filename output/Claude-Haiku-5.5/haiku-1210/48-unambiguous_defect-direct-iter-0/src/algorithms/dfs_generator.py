"""Depth-first search (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import (
    build_generation_failure,
    build_generation_result,
    prepare_generation,
)
from config import DIRECTIONS, PATH, WALL


def generate_dfs_maze(size, start_point=None, seed=None):
    """Generate a perfect maze with an iterative DFS.

    Two matrices are maintained:
        maze_map:   the maze itself (1 = wall, 0 = path)
        maze_state: visit status of each cell (1 = visited)
    The `memory` stack records the DFS progression; at each step a random
    unvisited neighbour two cells away is chosen and the wall between is removed.

    Args:
        size: int or (rows, cols). Even values are increased by one.
        start_point: [row, col] starting coordinate, default [0, 0].
        seed: Optional random seed for reproducibility.

    Returns:
        dict with keys success, maze_matrix, start_point, end_point,
        generation_time, statistics and error.
    """
    try:
        rows, cols, start = prepare_generation(size, start_point)
    except ValueError as exc:
        return build_generation_failure("dfs", str(exc))

    rng = random.Random(seed)
    began = time.perf_counter()

    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    s_row, s_col = start
    maze_map[s_row, s_col] = PATH
    maze_state[s_row, s_col] = 1
    memory = [(s_row, s_col)]

    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 1 <= n_row < rows - 1 and 1 <= n_col < cols - 1 and maze_state[n_row, n_col] == 0:
                candidates.append((n_row, n_col, row + d_row, col + d_col))
        if candidates:
            n_row, n_col, w_row, w_col = rng.choice(candidates)
            maze_map[w_row, w_col] = PATH
            maze_map[n_row, n_col] = PATH
            maze_state[n_row, n_col] = 1
            memory.append((n_row, n_col))
        else:
            memory.pop()

    elapsed = time.perf_counter() - began
    return build_generation_result("dfs", maze_map, start, elapsed)
