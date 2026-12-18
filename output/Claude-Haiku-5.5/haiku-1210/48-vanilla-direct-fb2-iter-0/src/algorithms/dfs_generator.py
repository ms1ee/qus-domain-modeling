"""Randomized depth-first (recursive backtracker) maze generation.

The maze is built on a lattice of logical cells located at even indices.
Passages are carved between neighbouring cells, which guarantees an acyclic
and fully connected maze.
"""

import random

import numpy as np

from algorithms.common import cell_grid_shape, normalize_generation_start, normalize_size

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(size, start_point=None, rng=None):
    """Generate a perfect maze using DFS.

    Args:
        size: int or (rows, cols).
        start_point: [row, col] starting position (default [0, 0]).
        rng: optional random.Random instance.

    Returns:
        (maze_map, start_coordinate) where maze_map is a uint8 ndarray of 0/1
        values and start_coordinate is the (row, col) actually used.
    """
    rng = rng if rng is not None else random.Random()
    rows, cols = normalize_size(size)
    start_r, start_c = normalize_generation_start(start_point, rows, cols)
    cell_rows, cell_cols = cell_grid_shape(rows, cols)

    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)  # 1 = visited

    ci, cj = start_r // 2, start_c // 2
    maze_state[ci, cj] = 1
    maze_map[2 * ci, 2 * cj] = 0
    memory = [(ci, cj)]

    while memory:
        ci, cj = memory[-1]
        unvisited = []
        for dr, dc in _DIRS:
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not maze_state[ni, nj]:
                unvisited.append((ni, nj))
        if not unvisited:
            memory.pop()
            continue
        ni, nj = rng.choice(unvisited)
        maze_state[ni, nj] = 1
        # Passage between cells (2ci, 2cj) and (2ni, 2nj) sits at (ci + ni, cj + nj).
        maze_map[ci + ni, cj + nj] = 0
        maze_map[2 * ni, 2 * nj] = 0
        memory.append((ni, nj))

    return maze_map, (start_r, start_c)
