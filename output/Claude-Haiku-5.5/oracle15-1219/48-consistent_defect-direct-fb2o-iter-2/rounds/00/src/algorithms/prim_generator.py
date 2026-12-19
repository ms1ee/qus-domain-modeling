"""Prim-style maze generation over a wall-status grid."""

import numpy as np

from config import DIRECTIONS, PATH
from algorithms.grid_utils import cell_grid_shape, carve_between

# Index of the opposite wall for each entry of DIRECTIONS (up<->down, left<->right).
OPPOSITE = (1, 0, 3, 2)


def generate_prim(rows, cols, start_cell, rng):
    """Generate a perfect maze with randomised Prim's algorithm.

    Each logical cell carries a visit flag and the presence status of its four
    walls (up, down, left, right). Opened walls are kept in the ``memory`` list
    and a random one is selected at each step until every cell is visited.

    Args:
        rows: matrix rows.
        cols: matrix columns.
        start_cell: logical cell (i, j) from which growth starts.
        rng: random.Random instance.

    Returns:
        numpy.ndarray of dtype int32 with values 0 (path) and 1 (wall).
    """
    n_rows, n_cols = cell_grid_shape(rows, cols)
    visited = np.zeros((n_rows, n_cols), dtype=bool)
    walls = np.ones((n_rows, n_cols, 4), dtype=bool)  # True = wall present
    memory = []  # candidate walls as (row, col, direction_index)

    def add_walls(cell):
        row, col = cell
        for d_index, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < n_rows and 0 <= n_col < n_cols:
                memory.append((row, col, d_index))

    visited[start_cell] = True
    add_walls(start_cell)

    while memory:
        pick = rng.randrange(len(memory))
        memory[pick], memory[-1] = memory[-1], memory[pick]
        row, col, d_index = memory.pop()
        d_row, d_col = DIRECTIONS[d_index]
        n_row, n_col = row + d_row, col + d_col
        if visited[n_row, n_col]:
            continue
        walls[row, col, d_index] = False
        walls[n_row, n_col, OPPOSITE[d_index]] = False
        visited[n_row, n_col] = True
        add_walls((n_row, n_col))

    matrix = np.ones((rows, cols), dtype=np.int32)
    for row in range(n_rows):
        for col in range(n_cols):
            matrix[2 * row, 2 * col] = PATH
            # Only the down (index 1) and right (index 3) walls need carving,
            # since up and left are carved from the neighbouring cell.
            for d_index in (1, 3):
                if not walls[row, col, d_index]:
                    d_row, d_col = DIRECTIONS[d_index]
                    carve_between(matrix, (row, col), (row + d_row, col + d_col))
    return matrix
