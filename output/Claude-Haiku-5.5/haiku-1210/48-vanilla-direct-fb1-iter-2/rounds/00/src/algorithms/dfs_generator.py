"""Depth-first (recursive backtracker) maze generation.

Two matrices are maintained:
    maze_map   - the maze itself (uint8, 1 = wall, 0 = path)
    maze_state - visit status of each logical cell
The `memory` list is the DFS stack of visited cells used for backtracking.
"""

import random

import numpy as np

from algorithms.common import DIRECTIONS, cell_grid_shape


def generate_dfs_maze(rows, cols, start_cell, rng=None):
    """Generate a perfect maze with randomised DFS.

    Args:
        rows: Maze row count.
        cols: Maze column count.
        start_cell: (cell_row, cell_col) logical cell to start carving from.
        rng: Optional random.Random instance for reproducibility.

    Returns:
        numpy.ndarray: uint8 maze matrix with values 0 and 1.
    """
    rng = rng if rng is not None else random.Random()
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    sr, sc = start_cell
    maze_state[sr, sc] = 1
    maze_map[2 * sr, 2 * sc] = 0
    memory = [(sr, sc)]

    while memory:
        cr, cc = memory[-1]
        candidates = []
        for dr, dc in DIRECTIONS:
            nr, nc = cr + dr, cc + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not maze_state[nr, nc]:
                candidates.append((dr, dc, nr, nc))
        if not candidates:
            memory.pop()  # backtrack
            continue
        dr, dc, nr, nc = rng.choice(candidates)
        maze_state[nr, nc] = 1
        maze_map[2 * cr + dr, 2 * cc + dc] = 0  # open the wall between cells
        maze_map[2 * nr, 2 * nc] = 0
        memory.append((nr, nc))

    return maze_map
