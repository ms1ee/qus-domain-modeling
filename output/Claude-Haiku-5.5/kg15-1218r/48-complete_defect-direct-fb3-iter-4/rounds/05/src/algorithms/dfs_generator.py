"""Depth-first (recursive backtracker) maze generation.

Matrix coordinates: cell (i, j) lives at matrix position (2i, 2j).
Walls between cells sit at odd positions. Matrix dimensions are odd.
"""

import numpy as np

from config import PATH, WALL

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(height, width, start, rng):
    """Generate a perfect maze with DFS.

    Args:
        height: Odd matrix height.
        width: Odd matrix width.
        start: Start point in matrix coordinates [row, col] (even values).
        rng: numpy.random.Generator used for random neighbour choice.

    Returns:
        numpy.ndarray (uint8) with values 0 (path) and 1 (wall).
    """
    maze_map = np.full((height, width), WALL, dtype=np.uint8)
    rows = (height + 1) // 2
    cols = (width + 1) // 2
    maze_state = np.zeros((rows, cols), dtype=bool)

    start_row, start_col = start[0] // 2, start[1] // 2
    maze_state[start_row, start_col] = True
    maze_map[2 * start_row, 2 * start_col] = PATH
    memory = [(start_row, start_col)]

    while memory:
        cur_row, cur_col = memory[-1]
        candidates = []
        for d_row, d_col in _DIRS:
            n_row, n_col = cur_row + d_row, cur_col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not maze_state[n_row, n_col]:
                candidates.append((n_row, n_col))
        if not candidates:
            memory.pop()
            continue
        n_row, n_col = candidates[int(rng.integers(len(candidates)))]
        maze_state[n_row, n_col] = True
        maze_map[cur_row + n_row, cur_col + n_col] = PATH
        maze_map[2 * n_row, 2 * n_col] = PATH
        memory.append((n_row, n_col))

    return maze_map
