"""Depth-first-search maze generation (recursive backtracker, iterative form)."""

import random

import numpy as np

_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(rows, cols, start_cell, rng=None):
    """Generate a perfect maze with DFS.

    Args:
        rows, cols: matrix dimensions.
        start_cell: (row, col) cell coordinate with even row and column.
        rng: random.Random instance used for neighbour selection.

    Returns:
        (maze_map, maze_state):
            maze_map   - uint8 matrix, 0 path / 1 wall.
            maze_state - uint8 matrix, 1 where a cell was visited.
    """
    if rng is None:
        rng = random.Random()
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    s_row, s_col = start_cell
    maze_map[s_row, s_col] = 0
    maze_state[s_row, s_col] = 1
    memory = [(s_row, s_col)]  # DFS state stack

    while memory:
        row, col = memory[-1]
        options = []
        for d_row, d_col in _STEPS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not maze_state[n_row, n_col]:
                options.append((n_row, n_col))
        if not options:
            memory.pop()  # backtrack
            continue
        n_row, n_col = rng.choice(options)
        maze_map[(row + n_row) // 2, (col + n_col) // 2] = 0  # open the wall
        maze_map[n_row, n_col] = 0
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))

    return maze_map, maze_state
