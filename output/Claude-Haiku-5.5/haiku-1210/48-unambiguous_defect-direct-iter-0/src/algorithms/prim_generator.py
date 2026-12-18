"""Prim's algorithm based maze generation."""

import random
import time

import numpy as np

from algorithms.common import (
    build_generation_failure,
    build_generation_result,
    prepare_generation,
)
from config import DIRECTIONS, PATH, WALL

# Layout of the per-cell vector (depth 5):
#   index 0: visited flag
#   index 1: north wall status (1 = present, 0 = removed)
#   index 2: east wall status
#   index 3: south wall status
#   index 4: west wall status
_VISITED = 0


def generate_prim_maze(size, start_point=None, seed=None):
    """Generate a perfect maze with Prim's algorithm.

    Each cell keeps a 5-element vector (visited flag and four wall statuses).
    The `memory` list holds the frontier walls (cell row, cell col, direction).
    A random frontier wall is picked each step; if the cell beyond it is
    unvisited the wall is removed and the new cell's walls join the frontier.
    Finally the wall status matrix is converted into the standard grid maze.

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
        return build_generation_failure("prim", str(exc))

    rng = random.Random(seed)
    began = time.perf_counter()

    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2
    cell_info = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cell_info[:, :, 1:] = 1

    memory = []

    def mark_visited(i, j):
        cell_info[i, j, _VISITED] = 1
        for d, (d_row, d_col) in enumerate(DIRECTIONS):
            n_i, n_j = i + d_row, j + d_col
            if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and not cell_info[n_i, n_j, _VISITED]:
                memory.append((i, j, d))

    s_i = (start[0] - 1) // 2
    s_j = (start[1] - 1) // 2
    mark_visited(s_i, s_j)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        i, j, d = memory.pop()
        d_row, d_col = DIRECTIONS[d]
        n_i, n_j = i + d_row, j + d_col
        if not (0 <= n_i < cell_rows and 0 <= n_j < cell_cols):
            continue
        if cell_info[n_i, n_j, _VISITED]:
            continue
        cell_info[i, j, 1 + d] = 0
        cell_info[n_i, n_j, 1 + (d + 2) % 4] = 0
        mark_visited(n_i, n_j)

    # Convert the wall status matrix into the standard maze grid.
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    for i in range(cell_rows):
        for j in range(cell_cols):
            maze_map[2 * i + 1, 2 * j + 1] = PATH
            if cell_info[i, j, 2] == 0 and j + 1 < cell_cols:
                maze_map[2 * i + 1, 2 * j + 2] = PATH
            if cell_info[i, j, 3] == 0 and i + 1 < cell_rows:
                maze_map[2 * i + 2, 2 * j + 1] = PATH

    elapsed = time.perf_counter() - began
    return build_generation_result("prim", maze_map, start, elapsed)
