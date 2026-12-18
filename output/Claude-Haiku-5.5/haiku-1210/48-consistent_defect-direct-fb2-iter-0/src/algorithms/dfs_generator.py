"""Depth-first (recursive backtracker) maze generation.

The maze lives on the lattice of cells sharing the start point's row and column
parity. Walls occupy every other position, and carving a passage between two
lattice cells also opens the wall cell between them.
"""

import numpy as np

from config import PATH_VALUE, WALL_VALUE
from utils.grid import lattice_end_point

DIRECTIONS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate(rows, cols, start, rng):
    """Generate a perfect maze using DFS.

    Returns (maze_map, maze_state, end_point) where maze_map is uint8 (0 path,
    1 wall) and maze_state holds visit flags (1 visited).
    """
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    s_row, s_col = start
    maze_map[s_row, s_col] = PATH_VALUE
    maze_state[s_row, s_col] = 1

    memory = [(s_row, s_col)]  # DFS stack of visited nodes
    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                candidates.append((n_row, n_col))
        if candidates:
            n_row, n_col = candidates[int(rng.integers(len(candidates)))]
            maze_map[(row + n_row) // 2, (col + n_col) // 2] = PATH_VALUE
            maze_map[n_row, n_col] = PATH_VALUE
            maze_state[n_row, n_col] = 1
            memory.append((n_row, n_col))
        else:
            memory.pop()  # backtrack

    return maze_map, maze_state, lattice_end_point(rows, cols, start)
