"""Prim-style maze generation using a frontier of candidate walls."""

import random
from typing import Optional, Sequence, Tuple

import numpy as np

from algorithms.common import DIRECTIONS, cell_grid_dims, snap_to_cell


def generate_prim_maze(
    rows: int,
    cols: int,
    start_point: Sequence[int] = (0, 0),
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, Tuple[int, int], Tuple[int, int]]:
    """Generate a maze with randomized Prim's algorithm.

    Per-cell state vector (depth 5):
        channel 0: visited flag
        channel 1: up wall status      (1 = closed, 0 = open)
        channel 2: down wall status
        channel 3: left wall status
        channel 4: right wall status

    Returns ``(maze_matrix, start, end)`` in the same format as the DFS generator.
    """
    rng = rng if rng is not None else random.Random()
    n_rows, n_cols = cell_grid_dims(rows, cols)
    s_row, s_col = snap_to_cell(rows, cols, start_point, "start_point")

    # state[r, c] = [visited, up, down, left, right]; all walls closed initially.
    state = np.ones((n_rows, n_cols, 5), dtype=np.uint8)
    state[:, :, 0] = 0
    # memory: opened-wall candidates as (cell_row, cell_col, direction_index).
    memory = []

    def add_walls(c_row: int, c_col: int) -> None:
        for k, (d_row, d_col) in enumerate(DIRECTIONS):
            n_r, n_c = c_row + d_row, c_col + d_col
            if 0 <= n_r < n_rows and 0 <= n_c < n_cols and not state[n_r, n_c, 0]:
                memory.append((c_row, c_col, k))

    state[s_row, s_col, 0] = 1
    add_walls(s_row, s_col)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        c_row, c_col, k = memory.pop()
        d_row, d_col = DIRECTIONS[k]
        n_r, n_c = c_row + d_row, c_col + d_col
        if state[n_r, n_c, 0]:
            continue  # neighbour already in the maze
        state[c_row, c_col, k + 1] = 0
        state[n_r, n_c, (k ^ 1) + 1] = 0  # opposite wall
        state[n_r, n_c, 0] = 1
        add_walls(n_r, n_c)

    # Convert the wall-status vectors into the standard 0/1 maze matrix.
    maze = np.ones((rows, cols), dtype=np.uint8)
    for c_row in range(n_rows):
        for c_col in range(n_cols):
            if state[c_row, c_col, 0]:
                maze[2 * c_row, 2 * c_col] = 0
            for k, (d_row, d_col) in enumerate(DIRECTIONS):
                if state[c_row, c_col, k + 1] == 0:
                    maze[2 * c_row + d_row, 2 * c_col + d_col] = 0

    start = (2 * s_row, 2 * s_col)
    end = (2 * (n_rows - 1), 2 * (n_cols - 1))
    return maze, start, end
