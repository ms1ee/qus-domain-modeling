"""Randomized depth-first (recursive backtracker) maze generation.

The maze is built on a grid of cells located at even matrix indices
([0,0], [0,2], ...). Passages between neighbouring cells are opened at the
odd index between them. The memory stack records the DFS state.
"""

import random

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE


def generate(rows, cols, start_point=(0, 0), rng=None):
    """Generate a perfect (acyclic, connected) maze with DFS.

    Args:
        rows: matrix row count (>= 1).
        cols: matrix column count (>= 1).
        start_point: [row, col] starting position; snapped to the cell grid.
        rng: optional random.Random instance.

    Returns:
        (maze_matrix uint8 array, start tuple, end tuple)
    """
    rng = rng if rng is not None else random.Random()
    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2

    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)  # maze shape
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)     # visit status
    depth = np.zeros((cell_rows, cell_cols), dtype=np.int64)

    start_cell = (int(start_point[0]) // 2, int(start_point[1]) // 2)
    maze_state[start_cell] = True
    maze_map[2 * start_cell[0], 2 * start_cell[1]] = PATH_VALUE

    memory = [start_cell]
    deepest = start_cell
    while memory:
        cur_row, cur_col = memory[-1]
        options = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = cur_row + d_row, cur_col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and not maze_state[n_row, n_col]:
                options.append((n_row, n_col))
        if not options:
            memory.pop()
            continue
        n_row, n_col = rng.choice(options)
        maze_state[n_row, n_col] = True
        depth[n_row, n_col] = depth[cur_row, cur_col] + 1
        maze_map[2 * n_row, 2 * n_col] = PATH_VALUE
        # Open the wall between the two cells (midpoint in matrix coordinates).
        maze_map[cur_row + n_row, cur_col + n_col] = PATH_VALUE
        memory.append((n_row, n_col))
        if depth[n_row, n_col] > depth[deepest]:
            deepest = (n_row, n_col)

    start = (2 * start_cell[0], 2 * start_cell[1])
    end = (2 * deepest[0], 2 * deepest[1])
    return maze_map, start, end
