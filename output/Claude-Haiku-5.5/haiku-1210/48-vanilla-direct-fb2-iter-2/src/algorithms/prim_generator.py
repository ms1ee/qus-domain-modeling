"""PRIM-based maze generation."""

import random

import numpy as np

from algorithms.common import CELL_DIRECTIONS, cell_grid_shape, normalize_size, snap_start
from config import DEFAULT_START_POINT

# Index of the opposite direction for each entry of CELL_DIRECTIONS.
OPPOSITE = (1, 0, 3, 2)


def generate_prim_maze(size, start_point=None, seed=None):
    """Generate a perfect maze using randomized Prim's algorithm.

    The cell state is a vector of depth 5 per cell:
    [visited, wall_up, wall_down, wall_left, wall_right] (1 = closed wall).
    The `memory` list stores frontier walls as (row, col, direction) entries.

    Returns:
        (maze_matrix, start_point) with uint8 0/1 matrix and [row, col] start.
    """
    rows, cols = normalize_size(size)
    start_row, start_col = snap_start(
        DEFAULT_START_POINT if start_point is None else start_point, rows, cols
    )
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    rng = random.Random(seed)

    wall_state = np.ones((cell_rows, cell_cols, 5), dtype=np.uint8)
    wall_state[:, :, 0] = 0
    memory = []

    def add_frontier(i, j):
        for d, (d_row, d_col) in enumerate(CELL_DIRECTIONS):
            n_i, n_j = i + d_row, j + d_col
            if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and not wall_state[n_i, n_j, 0]:
                memory.append((i, j, d))

    start_cell = ((start_row - 1) // 2, (start_col - 1) // 2)
    wall_state[start_cell[0], start_cell[1], 0] = 1
    add_frontier(*start_cell)

    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        i, j, d = memory.pop()
        d_row, d_col = CELL_DIRECTIONS[d]
        n_i, n_j = i + d_row, j + d_col
        if wall_state[n_i, n_j, 0]:
            continue  # wall leads to an already visited cell
        wall_state[i, j, 1 + d] = 0
        wall_state[n_i, n_j, 1 + OPPOSITE[d]] = 0
        wall_state[n_i, n_j, 0] = 1
        add_frontier(n_i, n_j)

    # Convert the wall-status vectors into the standard maze matrix.
    maze = np.ones((rows, cols), dtype=np.uint8)
    for i in range(cell_rows):
        for j in range(cell_cols):
            maze[2 * i + 1, 2 * j + 1] = 0
            for d, (d_row, d_col) in enumerate(CELL_DIRECTIONS):
                if wall_state[i, j, 1 + d] == 0:
                    maze[2 * i + 1 + d_row, 2 * j + 1 + d_col] = 0

    return maze, [start_row, start_col]
