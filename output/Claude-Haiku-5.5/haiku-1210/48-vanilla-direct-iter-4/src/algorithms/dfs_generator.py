"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from algorithms.grid_utils import DIRECTIONS


def generate_dfs_maze(cell_rows, cell_cols, start_cell, rng):
    """Generate a perfect maze (acyclic and connected) with randomized DFS.

    Args:
        cell_rows: Number of logical cell rows.
        cell_cols: Number of logical cell columns.
        start_cell: (row, col) logical cell where the search begins.
        rng: random.Random instance used for choosing neighbours.

    Returns:
        tuple: (maze_map, maze_state)
            maze_map: numpy.ndarray uint8 of shape (2*cell_rows-1, 2*cell_cols-1), values 0/1.
            maze_state: boolean numpy.ndarray of shape (cell_rows, cell_cols) with visit flags.
    """
    height = 2 * cell_rows - 1
    width = 2 * cell_cols - 1
    maze_map = np.ones((height, width), dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)

    s_row, s_col = start_cell
    maze_state[s_row, s_col] = True
    maze_map[2 * s_row, 2 * s_col] = 0

    memory = [(s_row, s_col)]
    while memory:
        row, col = memory[-1]
        unvisited = [
            (row + d_row, col + d_col)
            for d_row, d_col in DIRECTIONS
            if 0 <= row + d_row < cell_rows
            and 0 <= col + d_col < cell_cols
            and not maze_state[row + d_row, col + d_col]
        ]
        if not unvisited:
            memory.pop()  # backtrack
            continue
        n_row, n_col = unvisited[rng.randrange(len(unvisited))]
        # Open the passage between (row, col) and (n_row, n_col).
        maze_map[row + n_row, col + n_col] = 0
        maze_map[2 * n_row, 2 * n_col] = 0
        maze_state[n_row, n_col] = True
        memory.append((n_row, n_col))
    return maze_map, maze_state
