"""Depth-first search (recursive backtracker) maze generation."""

import numpy as np

from algorithms.common import cell_grid_shape
from config import PATH, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows: Matrix row count.
        cols: Matrix column count.
        start_point: (row, col) matrix coordinates of the starting cell
            (both coordinates even).
        rng: random.Random instance used for random neighbour selection.

    Returns:
        Tuple (maze_matrix, memory): a uint8 matrix with values 0/1 and the
        list of cells in the order they were expanded.
    """
    maze = np.full((rows, cols), WALL, dtype=np.uint8)
    cells_r, cells_c = cell_grid_shape(rows, cols)
    visited = np.zeros((cells_r, cells_c), dtype=bool)

    start_cell = (start_point[0] // 2, start_point[1] // 2)
    visited[start_cell] = True
    maze[2 * start_cell[0], 2 * start_cell[1]] = PATH

    memory = [start_cell]  # DFS stack of cells being expanded
    order = [start_cell]
    while memory:
        c_row, c_col = memory[-1]
        candidates = []
        for d_row, d_col in DIRECTIONS:
            n_row = c_row + d_row
            n_col = c_col + d_col
            if 0 <= n_row < cells_r and 0 <= n_col < cells_c and not visited[n_row, n_col]:
                candidates.append((n_row, n_col, d_row, d_col))
        if not candidates:
            memory.pop()  # backtrack
            continue
        n_row, n_col, d_row, d_col = candidates[rng.randrange(len(candidates))]
        visited[n_row, n_col] = True
        # Open the wall between the current cell and the chosen neighbour.
        maze[2 * c_row + d_row, 2 * c_col + d_col] = PATH
        maze[2 * n_row, 2 * n_col] = PATH
        memory.append((n_row, n_col))
        order.append((n_row, n_col))
    return maze, order
