"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from config import WALL_VALUE, OPEN_VALUE
from utils.coords import CARDINAL_STEPS, Point


def generate_dfs(shape, start: Point, rng: np.random.Generator) -> np.ndarray:
    """Generate a perfect maze with an iterative DFS.

    Cells live on even indices; odd indices hold the walls/passages between them.
    The `maze_map` holds the maze and `maze_state` the visit status of cells.
    The `memory` stack records the DFS states; a random unvisited neighbour
    at distance two is carved on each expansion.

    Args:
        shape: (rows, cols) of the output matrix.
        start: starting cell (must have even coordinates).
        rng: numpy random generator.

    Returns:
        uint8 maze matrix with values 0 (open) and 1 (wall).
    """
    rows, cols = shape
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=bool)

    s_row, s_col = start
    maze_map[s_row, s_col] = OPEN_VALUE
    maze_state[s_row, s_col] = True
    memory = [(s_row, s_col)]

    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in CARDINAL_STEPS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not maze_state[n_row, n_col]:
                candidates.append((d_row, d_col))
        if not candidates:
            memory.pop()
            continue
        d_row, d_col = candidates[int(rng.integers(len(candidates)))]
        n_row, n_col = row + 2 * d_row, col + 2 * d_col
        maze_map[row + d_row, col + d_col] = OPEN_VALUE
        maze_map[n_row, n_col] = OPEN_VALUE
        maze_state[n_row, n_col] = True
        memory.append((n_row, n_col))

    return maze_map
