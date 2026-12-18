"""Prim's algorithm maze generation.

Matrix coordinates: cell (i, j) lives at matrix position (2i, 2j).
Walls between cells sit at odd positions. Matrix dimensions are odd.
"""

import numpy as np

from config import PATH, WALL

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_prim_maze(height, width, start, rng):
    """Generate a perfect maze with Prim's algorithm.

    Args:
        height: Odd matrix height.
        width: Odd matrix width.
        start: Start point in matrix coordinates [row, col] (even values).
        rng: numpy.random.Generator used for random wall selection.

    Returns:
        numpy.ndarray (uint8) with values 0 (path) and 1 (wall).
    """
    maze_map = np.full((height, width), WALL, dtype=np.uint8)
    rows = (height + 1) // 2
    cols = (width + 1) // 2
    visited = np.zeros((rows, cols), dtype=bool)
    memory = []  # candidate walls: (inside_row, inside_col, outside_row, outside_col)

    def add_frontier(cell_row, cell_col):
        for d_row, d_col in _DIRS:
            n_row, n_col = cell_row + d_row, cell_col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not visited[n_row, n_col]:
                memory.append((cell_row, cell_col, n_row, n_col))

    start_row, start_col = start[0] // 2, start[1] // 2
    visited[start_row, start_col] = True
    maze_map[2 * start_row, 2 * start_col] = PATH
    add_frontier(start_row, start_col)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        cell_row, cell_col, n_row, n_col = memory.pop()
        if visited[n_row, n_col]:
            continue
        visited[n_row, n_col] = True
        maze_map[cell_row + n_row, cell_col + n_col] = PATH
        maze_map[2 * n_row, 2 * n_col] = PATH
        add_frontier(n_row, n_col)

    return maze_map
