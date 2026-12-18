"""Depth-first (recursive-backtracker style) maze generation."""

import numpy as np

from algorithms.common import cell_grid_shape
from config import DIRECTIONS


def generate_dfs_maze(shape, start_cell, rng):
    """Generate a perfect maze using an explicit DFS memory stack.

    Args:
        shape: ``(rows, cols)`` odd matrix shape.
        start_cell: ``(cell_row, cell_col)`` logical cell where carving starts.
        rng: a ``random.Random`` instance used for neighbour selection.

    Returns:
        uint8 numpy array of shape ``shape`` with values 0 (path) and 1 (wall).
    """
    rows, cols = shape
    cell_rows, cell_cols = cell_grid_shape(shape)

    # maze_map: the maze itself (1 = wall, 0 = path).
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    # maze_state: visit status of each logical cell (0 = unvisited, 1 = visited).
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    s_row, s_col = start_cell
    maze_state[s_row, s_col] = 1
    maze_map[2 * s_row, 2 * s_col] = 0

    memory = [(s_row, s_col)]
    while memory:
        row, col = memory[-1]
        options = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if (0 <= n_row < cell_rows and 0 <= n_col < cell_cols
                    and maze_state[n_row, n_col] == 0):
                options.append((n_row, n_col, d_row, d_col))
        if not options:
            memory.pop()
            continue
        n_row, n_col, d_row, d_col = options[rng.randrange(len(options))]
        # Open the passage between the current cell and the chosen neighbour.
        maze_map[2 * row + d_row, 2 * col + d_col] = 0
        maze_map[2 * n_row, 2 * n_col] = 0
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))
    return maze_map
