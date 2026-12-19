"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from config import DIRECTIONS, PATH, WALL
from algorithms.grid_utils import cell_grid_shape, carve_between, cell_to_matrix


def generate_dfs(rows, cols, start_cell, rng):
    """Generate a perfect (acyclic, connected) maze using randomised DFS.

    Args:
        rows: matrix rows.
        cols: matrix columns.
        start_cell: logical cell (i, j) where the DFS starts.
        rng: random.Random instance used for neighbour selection.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
    """
    n_rows, n_cols = cell_grid_shape(rows, cols)
    matrix = np.full((rows, cols), WALL, dtype=np.uint8)
    visited = np.zeros((n_rows, n_cols), dtype=bool)

    matrix[cell_to_matrix(start_cell)] = PATH
    visited[start_cell] = True
    memory = [start_cell]  # DFS state stack

    while memory:
        current = memory[-1]
        candidates = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = current[0] + d_row, current[1] + d_col
            if 0 <= n_row < n_rows and 0 <= n_col < n_cols and not visited[n_row, n_col]:
                candidates.append((n_row, n_col))
        if candidates:
            nxt = rng.choice(candidates)
            carve_between(matrix, current, nxt)
            visited[nxt] = True
            memory.append(nxt)
        else:
            memory.pop()
    return matrix
