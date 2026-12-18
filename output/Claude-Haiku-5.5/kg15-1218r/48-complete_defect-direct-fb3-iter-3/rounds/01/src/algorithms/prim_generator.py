"""Randomised Prim maze generation."""

import numpy as np

from config import PATH, WALL


def generate_prim_maze(shape, start, rng):
    """Generate a perfect maze using Prim's algorithm over opened-wall candidates.

    Args:
        shape: (rows, cols), both odd.
        start: (row, col) open cell position with odd coordinates.
        rng: random.Random instance used for choosing candidate walls.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
    """
    rows, cols = shape
    maze = np.full((rows, cols), WALL, dtype=np.uint8)   # wall statuses
    in_maze = np.zeros((rows, cols), dtype=bool)         # visit flags
    memory = []  # candidate walls: (wall_row, wall_col, cell_row, cell_col)

    def open_cell(row, col):
        maze[row, col] = PATH
        in_maze[row, col] = True
        for d_row, d_col in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not in_maze[n_row, n_col]:
                memory.append((row + d_row // 2, col + d_col // 2, n_row, n_col))

    open_cell(start[0], start[1])
    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        w_row, w_col, n_row, n_col = memory.pop()
        if in_maze[n_row, n_col]:
            continue
        maze[w_row, w_col] = PATH
        open_cell(n_row, n_col)
    return maze
