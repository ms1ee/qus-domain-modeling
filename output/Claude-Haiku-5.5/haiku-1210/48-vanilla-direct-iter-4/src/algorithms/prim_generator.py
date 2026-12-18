"""Prim-style randomized maze generation."""

import numpy as np

from algorithms.grid_utils import DIRECTIONS


def generate_prim_maze(cell_rows, cell_cols, start_cell, rng):
    """Generate a perfect maze using randomized Prim's algorithm.

    The `memory` list holds the candidate walls (edges between a visited cell
    and an unvisited neighbour). A random wall is selected each step; if its
    far cell is still unvisited the wall is opened, guaranteeing connectivity
    and acyclicity.

    Args:
        cell_rows: Number of logical cell rows.
        cell_cols: Number of logical cell columns.
        start_cell: (row, col) logical cell where growth begins.
        rng: random.Random instance.

    Returns:
        tuple: (maze_map, visit_state)
            maze_map: numpy.ndarray uint8 with values 0/1 of shape (2*cell_rows-1, 2*cell_cols-1).
            visit_state: boolean numpy.ndarray of visit flags per logical cell.
    """
    height = 2 * cell_rows - 1
    width = 2 * cell_cols - 1
    maze_map = np.ones((height, width), dtype=np.uint8)
    visited = np.zeros((cell_rows, cell_cols), dtype=bool)

    def add_walls(cell):
        row, col = cell
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and not visited[n_row, n_col]:
                memory.append((cell, (n_row, n_col)))

    s_row, s_col = start_cell
    visited[s_row, s_col] = True
    maze_map[2 * s_row, 2 * s_col] = 0
    memory = []
    add_walls((s_row, s_col))

    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        cell_a, cell_b = memory.pop()
        if visited[cell_b]:
            continue
        # Open the wall between cell_a and cell_b.
        maze_map[cell_a[0] + cell_b[0], cell_a[1] + cell_b[1]] = 0
        maze_map[2 * cell_b[0], 2 * cell_b[1]] = 0
        visited[cell_b] = True
        add_walls(cell_b)
    return maze_map, visited
