"""Prim's algorithm maze generation."""

import numpy as np

from algorithms.common import cell_grid_shape
from config import PATH, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_prim_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with randomized Prim's algorithm.

    Args:
        rows: Matrix row count.
        cols: Matrix column count.
        start_point: (row, col) matrix coordinates of the starting cell
            (both coordinates even).
        rng: random.Random instance used for random wall selection.

    Returns:
        Tuple (maze_matrix, order): a uint8 matrix with values 0/1 and the
        list of cells in the order they were added to the maze.
    """
    maze = np.full((rows, cols), WALL, dtype=np.uint8)
    cells_r, cells_c = cell_grid_shape(rows, cols)
    visited = np.zeros((cells_r, cells_c), dtype=bool)  # visit flags

    start_cell = (start_point[0] // 2, start_point[1] // 2)
    visited[start_cell] = True
    maze[2 * start_cell[0], 2 * start_cell[1]] = PATH

    memory = []  # opened-wall candidates: (wall_row, wall_col, target_row, target_col)
    order = [start_cell]

    def add_frontier(cell_row, cell_col):
        for d_row, d_col in DIRECTIONS:
            n_row = cell_row + d_row
            n_col = cell_col + d_col
            if 0 <= n_row < cells_r and 0 <= n_col < cells_c and not visited[n_row, n_col]:
                wall = (2 * cell_row + d_row, 2 * cell_col + d_col)
                memory.append((wall[0], wall[1], n_row, n_col))

    add_frontier(*start_cell)
    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        wall_row, wall_col, t_row, t_col = memory.pop()
        if visited[t_row, t_col]:
            continue
        visited[t_row, t_col] = True
        maze[wall_row, wall_col] = PATH
        maze[2 * t_row, 2 * t_col] = PATH
        add_frontier(t_row, t_col)
        order.append((t_row, t_col))
    return maze, order
