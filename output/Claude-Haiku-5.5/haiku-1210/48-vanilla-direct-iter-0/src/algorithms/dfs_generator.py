"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from config import DIRECTIONS


def generate_dfs_maze(rows, cols, start, rng):
    """Generate a perfect maze with iterative DFS.

    Parameters
    ----------
    rows, cols : int
        Odd matrix dimensions.
    start : tuple[int, int]
        Starting cell in matrix coordinates; must have even row and column.
    rng : random.Random
        Random source used to pick unvisited neighbours.

    Returns
    -------
    (maze_map, maze_state)
        maze_map is a uint8 matrix of 0 (path) and 1 (wall). maze_state is a
        uint8 matrix marking cells visited during generation.
    """
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    s_row, s_col = start
    maze_map[s_row, s_col] = 0
    maze_state[s_row, s_col] = 1
    memory = [(s_row, s_col)]

    while memory:
        row, col = memory[-1]
        options = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                options.append((d_row, d_col, n_row, n_col))
        if options:
            d_row, d_col, n_row, n_col = rng.choice(options)
            maze_map[row + d_row, col + d_col] = 0
            maze_map[n_row, n_col] = 0
            maze_state[n_row, n_col] = 1
            memory.append((n_row, n_col))
        else:
            memory.pop()

    return maze_map, maze_state
