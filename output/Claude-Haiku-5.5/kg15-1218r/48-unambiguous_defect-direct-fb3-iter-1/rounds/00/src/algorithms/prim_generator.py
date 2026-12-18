"""Prim's algorithm based maze generation."""

import numpy as np

from .common import cell_shape

# Direction index d maps to (row offset, col offset); wall channel is 1 + d.
# Channels: 0 = visited flag, 1 = North wall, 2 = East wall, 3 = South wall, 4 = West wall.
_DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))


def _add_frontier(memory, state, i, j, rows, cols):
    for d, (d_row, d_col) in enumerate(_DIRECTIONS):
        n_i, n_j = i + d_row, j + d_col
        if 0 <= n_i < rows and 0 <= n_j < cols and not state[n_i, n_j, 0]:
            memory.append((i, j, d))


def generate(height, width, start, rng):
    """Generate a perfect maze with randomised Prim's algorithm.

    Args:
        height, width: matrix dimensions.
        start: even-coordinate start cell (matrix coordinates).
        rng: numpy random Generator.

    Returns:
        (maze_map, maze_state):
            maze_map   - uint8 matrix of 0 (path) and 1 (wall).
            maze_state - uint8 array of shape (rows, cols, 5): visit flag and four wall flags.
    """
    rows, cols = cell_shape(height, width)
    state = np.zeros((rows, cols, 5), dtype=np.uint8)
    state[:, :, 1:] = 1  # all walls initially present

    start_i, start_j = start[0] // 2, start[1] // 2
    state[start_i, start_j, 0] = 1
    memory = []
    _add_frontier(memory, state, start_i, start_j, rows, cols)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        cur_i, cur_j, d = memory.pop()
        if state[cur_i, cur_j, 0] == 0:
            continue
        d_row, d_col = _DIRECTIONS[d]
        n_i, n_j = cur_i + d_row, cur_j + d_col
        if state[n_i, n_j, 0]:
            continue
        opposite = (d + 2) % 4
        state[cur_i, cur_j, 1 + d] = 0
        state[n_i, n_j, 1 + opposite] = 0
        state[n_i, n_j, 0] = 1
        _add_frontier(memory, state, n_i, n_j, rows, cols)

    maze_map = np.ones((height, width), dtype=np.uint8)
    maze_map[0::2, 0::2] = 0  # logical cells
    for i, j in np.argwhere(state[:, :-1, 2] == 0):  # east passages
        maze_map[2 * i, 2 * j + 1] = 0
    for i, j in np.argwhere(state[:-1, :, 3] == 0):  # south passages
        maze_map[2 * i + 1, 2 * j] = 0
    return maze_map, state
