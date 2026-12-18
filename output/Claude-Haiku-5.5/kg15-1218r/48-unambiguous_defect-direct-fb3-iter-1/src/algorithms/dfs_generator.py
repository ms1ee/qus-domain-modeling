"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from .common import cell_shape

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate(height, width, start, rng):
    """Generate a perfect maze with iterative DFS.

    Args:
        height, width: matrix dimensions.
        start: even-coordinate start cell (matrix coordinates).
        rng: numpy random Generator.

    Returns:
        (maze_map, maze_state):
            maze_map   - uint8 matrix of 0 (path) and 1 (wall).
            maze_state - uint8 cell-level visit status matrix.
    """
    rows, cols = cell_shape(height, width)
    maze_map = np.ones((height, width), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    start_i, start_j = start[0] // 2, start[1] // 2
    memory = [(start_i, start_j)]
    maze_state[start_i, start_j] = 1
    maze_map[2 * start_i, 2 * start_j] = 0

    while memory:
        cur_i, cur_j = memory[-1]
        options = []
        for d_row, d_col in _DIRECTIONS:
            n_i, n_j = cur_i + d_row, cur_j + d_col
            if 0 <= n_i < rows and 0 <= n_j < cols and not maze_state[n_i, n_j]:
                options.append((n_i, n_j, d_row, d_col))
        if not options:
            memory.pop()
            continue
        n_i, n_j, d_row, d_col = options[int(rng.integers(len(options)))]
        maze_map[2 * cur_i + d_row, 2 * cur_j + d_col] = 0
        maze_map[2 * n_i, 2 * n_j] = 0
        maze_state[n_i, n_j] = 1
        memory.append((n_i, n_j))

    return maze_map, maze_state
