"""Prim's algorithm based maze generation."""

import numpy as np

from algorithms.common import carve_between, cell_neighbors, new_wall_grid
from config import PASSAGE


def generate_prim(rows, cols, start, rng):
    """Generate a perfect maze using randomized Prim's algorithm.

    Args:
        rows: Number of maze rows.
        cols: Number of maze columns.
        start: Starting cell as [row, column] (must lie on the cell lattice).
        rng: A random.Random instance used for random wall selection.

    Returns:
        numpy.ndarray: uint8 maze matrix containing only 0 (passage) and 1 (wall).
    """
    maze_map = new_wall_grid(rows, cols)
    visited = np.zeros((rows, cols), dtype=bool)  # visit flags
    memory = []  # list of candidate walls: ((from_row, from_col), (to_row, to_col))

    start_row, start_col = start
    maze_map[start_row, start_col] = PASSAGE
    visited[start_row, start_col] = True
    for neighbor in cell_neighbors(start_row, start_col, rows, cols):
        memory.append(((start_row, start_col), neighbor))

    while memory:
        # Randomly pick an opened-wall candidate (swap-remove for O(1) deletion).
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        (from_row, from_col), (to_row, to_col) = memory.pop()
        if visited[to_row, to_col]:
            continue
        carve_between(maze_map, from_row, from_col, to_row, to_col)
        visited[to_row, to_col] = True
        for neighbor in cell_neighbors(to_row, to_col, rows, cols):
            if not visited[neighbor]:
                memory.append(((to_row, to_col), neighbor))

    return maze_map
