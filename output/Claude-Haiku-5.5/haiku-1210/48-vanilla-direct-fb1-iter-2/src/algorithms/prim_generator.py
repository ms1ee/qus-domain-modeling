"""Prim-style maze generation.

Each logical cell is described by a vector of depth 5:
    index 0 - visited flag
    index 1 - wall status upward   (1 = wall present, 0 = opened)
    index 2 - wall status downward
    index 3 - wall status leftward
    index 4 - wall status rightward
The `memory` list holds the frontier of candidate walls (cell, direction).
A random frontier wall is opened whenever it leads to an unvisited cell,
which keeps the maze connected and acyclic.
"""

import random

import numpy as np

from algorithms.common import DIRECTIONS, cell_grid_shape


def generate_prim_maze(rows, cols, start_cell, rng=None):
    """Generate a perfect maze with randomised Prim's algorithm.

    Args:
        rows: Maze row count.
        cols: Maze column count.
        start_cell: (cell_row, cell_col) logical cell where growth begins.
        rng: Optional random.Random instance for reproducibility.

    Returns:
        numpy.ndarray: uint8 maze matrix with values 0 and 1.
    """
    rng = rng if rng is not None else random.Random()
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    cell_info = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cell_info[:, :, 1:] = 1  # all walls initially present
    memory = []  # frontier of opened-able walls: (row, col, direction index)

    def open_cell(r, c):
        cell_info[r, c, 0] = 1
        for d, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not cell_info[nr, nc, 0]:
                memory.append((r, c, d))

    sr, sc = start_cell
    open_cell(sr, sc)
    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        r, c, d = memory.pop()
        dr, dc = DIRECTIONS[d]
        nr, nc = r + dr, c + dc
        if cell_info[nr, nc, 0]:
            continue
        cell_info[r, c, 1 + d] = 0
        cell_info[nr, nc, 1 + (d ^ 1)] = 0  # opposite direction
        open_cell(nr, nc)

    return wall_status_to_maze(cell_info, rows, cols)


def wall_status_to_maze(cell_info, rows, cols):
    """Convert the per-cell wall status matrix into a standard maze matrix."""
    cell_rows, cell_cols, _ = cell_info.shape
    maze = np.ones((rows, cols), dtype=np.uint8)
    for i in range(cell_rows):
        for j in range(cell_cols):
            maze[2 * i, 2 * j] = 0
            if j + 1 < cell_cols and cell_info[i, j, 4] == 0:
                maze[2 * i, 2 * j + 1] = 0
            if i + 1 < cell_rows and cell_info[i, j, 2] == 0:
                maze[2 * i + 1, 2 * j] = 0
    return maze
