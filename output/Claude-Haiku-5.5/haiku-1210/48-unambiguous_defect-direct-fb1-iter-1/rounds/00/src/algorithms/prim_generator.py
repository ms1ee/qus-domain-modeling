"""Prim's algorithm maze generator."""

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

# Channel layout of the per-cell state vector (depth 5).
CH_VISITED = 0
CH_WALL_NORTH = 1
CH_WALL_SOUTH = 2
CH_WALL_WEST = 3
CH_WALL_EAST = 4
_DIRECTION_CHANNEL = {(-1, 0): CH_WALL_NORTH, (1, 0): CH_WALL_SOUTH,
                      (0, -1): CH_WALL_WEST, (0, 1): CH_WALL_EAST}


def generate_prim_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with randomized Prim's algorithm.

    cell_state -- array of shape (cell_rows, cell_cols, 5): visit flag and four wall flags.
    memory     -- frontier list of candidate edges (row, col, dr, dc).

    Returns a dict with maze_matrix, start_point, end_point, generation_time, etc.
    """
    rows, cols = normalize_size(size)
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    start_row, start_col, start_matrix = resolve_start(start_point, rows, cols, cell_rows, cell_cols)
    rng = random.Random(seed)

    began = time.perf_counter()
    cell_state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cell_state[:, :, 1:] = 1  # all walls present initially
    memory = []

    def mark_visited(r, c):
        cell_state[r, c, CH_VISITED] = 1
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and cell_state[nr, nc, CH_VISITED] == 0:
                memory.append((r, c, dr, dc))

    mark_visited(start_row, start_col)
    while memory:
        idx = rng.randrange(len(memory))
        r, c, dr, dc = memory[idx]
        memory[idx] = memory[-1]
        memory.pop()
        nr, nc = r + dr, c + dc
        if cell_state[nr, nc, CH_VISITED]:
            continue
        cell_state[r, c, _DIRECTION_CHANNEL[(dr, dc)]] = 0
        cell_state[nr, nc, _DIRECTION_CHANNEL[(-dr, -dc)]] = 0
        mark_visited(nr, nc)

    # Convert the wall-status vector field into the standard maze matrix.
    core = np.full((2 * cell_rows + 1, 2 * cell_cols + 1), WALL_VALUE, dtype=np.uint8)
    for r in range(cell_rows):
        for c in range(cell_cols):
            core[2 * r + 1, 2 * c + 1] = PATH_VALUE
            if cell_state[r, c, CH_WALL_SOUTH] == 0:
                core[2 * r + 2, 2 * c + 1] = PATH_VALUE
            if cell_state[r, c, CH_WALL_EAST] == 0:
                core[2 * r + 1, 2 * c + 2] = PATH_VALUE

    elapsed = time.perf_counter() - began
    return build_generation_result(core, rows, cols, start_matrix, "prim", elapsed)
