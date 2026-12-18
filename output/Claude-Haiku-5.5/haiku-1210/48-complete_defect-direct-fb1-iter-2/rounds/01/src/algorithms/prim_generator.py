"""Prim's algorithm based maze generation."""

import numpy as np

from config import WALL_VALUE, OPEN_VALUE
from utils.coords import CARDINAL_STEPS, Point


def generate_prim(shape, start: Point, rng: np.random.Generator) -> np.ndarray:
    """Generate a perfect maze with Prim's algorithm.

    `visited` holds the visit flags of cells and `maze_map` the wall statuses.
    `memory` holds the candidate walls (wall position and target cell). A random
    candidate is selected each step; if its target cell is unvisited the wall is
    opened and the target cell joins the maze, guaranteeing connectivity.

    Args:
        shape: (rows, cols) of the output matrix.
        start: starting cell (must have even coordinates).
        rng: numpy random generator.

    Returns:
        uint8 maze matrix with values 0 (open) and 1 (wall).
    """
    rows, cols = shape
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    visited = np.zeros((rows, cols), dtype=bool)

    s_row, s_col = start
    maze_map[s_row, s_col] = OPEN_VALUE
    visited[s_row, s_col] = True
    memory = []

    def add_walls(row: int, col: int) -> None:
        for d_row, d_col in CARDINAL_STEPS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not visited[n_row, n_col]:
                memory.append((row + d_row, col + d_col, n_row, n_col))

    add_walls(s_row, s_col)
    while memory:
        index = int(rng.integers(len(memory)))
        memory[index], memory[-1] = memory[-1], memory[index]
        w_row, w_col, n_row, n_col = memory.pop()
        if visited[n_row, n_col]:
            continue
        maze_map[w_row, w_col] = OPEN_VALUE
        maze_map[n_row, n_col] = OPEN_VALUE
        visited[n_row, n_col] = True
        add_walls(n_row, n_col)

    return maze_map
