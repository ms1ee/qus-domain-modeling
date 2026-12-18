"""Prim-style randomized maze generation.

Each passage cell is represented by a depth-5 vector:
    [visited, wall_up, wall_down, wall_left, wall_right]
where wall flags are 1 when closed and 0 when opened. The `memory` list holds
frontier walls (cell row, cell col, direction). A random frontier wall is chosen
each step; if the wall leads to an unvisited cell it is opened.
"""
import random
from time import perf_counter

import numpy as np

from algorithms.common import farthest_cell, normalize_size, snap_to_cell

_DIRECTION_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # up, down, left, right
_OPPOSITE = (1, 0, 3, 2)


def generate_prim_maze(size, start_point=(0, 0), seed=None):
    """Generate an acyclic, connected maze with a Prim-style frontier process.

    Args:
        size: int or (rows, cols) maze dimensions (even values are increased by 1).
        start_point: [row, col] start; snapped to the nearest passage cell.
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

    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2

    began = perf_counter()
    cells = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cells[:, :, 1:] = 1  # all walls start closed

    memory = []

    def add_frontier(i, j):
        for d, (d_i, d_j) in enumerate(_DIRECTION_STEPS):
            n_i, n_j = i + d_i, j + d_j
            if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols:
                memory.append((i, j, d))

    s_i, s_j = (start_row - 1) // 2, (start_col - 1) // 2
    cells[s_i, s_j, 0] = 1
    add_frontier(s_i, s_j)

    while memory:
        k = rng.randrange(len(memory))
        memory[k], memory[-1] = memory[-1], memory[k]
        i, j, d = memory.pop()
        d_i, d_j = _DIRECTION_STEPS[d]
        n_i, n_j = i + d_i, j + d_j
        if cells[n_i, n_j, 0]:
            continue
        cells[i, j, 1 + d] = 0
        cells[n_i, n_j, 1 + _OPPOSITE[d]] = 0
        cells[n_i, n_j, 0] = 1
        add_frontier(n_i, n_j)

    # Convert the cell wall-status structure into the standard maze matrix.
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    for i in range(cell_rows):
        for j in range(cell_cols):
            maze_map[2 * i + 1, 2 * j + 1] = 0
            if cells[i, j, 2] == 0:  # wall down opened
                maze_map[2 * i + 2, 2 * j + 1] = 0
            if cells[i, j, 4] == 0:  # wall right opened
                maze_map[2 * i + 1, 2 * j + 2] = 0
    elapsed = perf_counter() - began

    end_cell = farthest_cell(maze_map, (start_row, start_col))
    return {
        "maze_matrix": maze_map,
        "start_point": [start_row, start_col],
        "end_point": [int(end_cell[0]), int(end_cell[1])],
        "generation_time": elapsed,
        "algorithm": "prim",
    }
