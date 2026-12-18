"""Depth-first search (recursive backtracker) maze generation."""

import numpy as np

from algorithms.common import carve_between, cell_neighbors, new_wall_grid
from config import PASSAGE


def generate_dfs(rows, cols, start, rng):
    """Generate a perfect maze using iterative DFS.

    Args:
        rows: Number of maze rows.
        cols: Number of maze columns.
        start: Starting cell as [row, column] (must lie on the cell lattice).
        rng: A random.Random instance used for random neighbour selection.

    Returns:
        numpy.ndarray: uint8 maze matrix containing only 0 (passage) and 1 (wall).
    """
    maze_map = new_wall_grid(rows, cols)
    maze_state = np.zeros((rows, cols), dtype=bool)  # visit status
    memory = []  # DFS stack of visited cells

    start_row, start_col = start
    maze_map[start_row, start_col] = PASSAGE
    maze_state[start_row, start_col] = True
    memory.append((start_row, start_col))

    while memory:
        row, col = memory[-1]
        unvisited = [
            (n_row, n_col)
            for n_row, n_col in cell_neighbors(row, col, rows, cols)
            if not maze_state[n_row, n_col]
        ]
        if not unvisited:
            memory.pop()  # backtrack
            continue
        next_row, next_col = rng.choice(unvisited)
        carve_between(maze_map, row, col, next_row, next_col)
        maze_state[next_row, next_col] = True
        memory.append((next_row, next_col))

    return maze_map
