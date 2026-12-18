"""Depth-first (recursive backtracker) maze generation.

The maze matrix (maze_map) stores 1 for walls and 0 for paths. The visit
matrix (maze_state) marks passage cells already carved. A `memory` stack keeps
the DFS state so the algorithm can backtrack from dead ends.
"""
import random
from time import perf_counter

import numpy as np

from algorithms.common import farthest_cell, normalize_size, snap_to_cell

_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(size, start_point=(0, 0), seed=None):
    """Generate an acyclic, connected maze with DFS.

    Args:
        size: int or (rows, cols) maze dimensions (even values are increased by 1).
        start_point: [row, col] carving start; snapped to the nearest passage cell.
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_matrix (uint8, values 0/1), start_point, end_point,
        generation_time (seconds) and algorithm.

    Raises:
        ValueError for invalid size or out-of-bounds start point.
    """
    rows, cols = normalize_size(size)
    start_row, start_col = snap_to_cell(start_point, rows, cols)
    rng = random.Random(seed)

    began = perf_counter()
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    maze_state[start_row, start_col] = 1
    maze_map[start_row, start_col] = 0
    memory = [(start_row, start_col)]

    while memory:
        row, col = memory[-1]
        options = []
        for d_row, d_col in _STEPS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                options.append((n_row, n_col, d_row, d_col))
        if not options:
            memory.pop()
            continue
        n_row, n_col, d_row, d_col = rng.choice(options)
        maze_map[row + d_row // 2, col + d_col // 2] = 0
        maze_map[n_row, n_col] = 0
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))
    elapsed = perf_counter() - began

    end_cell = farthest_cell(maze_map, (start_row, start_col))
    return {
        "maze_matrix": maze_map,
        "start_point": [start_row, start_col],
        "end_point": [int(end_cell[0]), int(end_cell[1])],
        "generation_time": elapsed,
        "algorithm": "dfs",
    }
