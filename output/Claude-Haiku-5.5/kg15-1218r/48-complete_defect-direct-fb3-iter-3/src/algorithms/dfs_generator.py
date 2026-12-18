"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from config import PATH, WALL


def generate_dfs_maze(shape, start, rng):
    """Generate a perfect maze with an explicit DFS memory stack.

    Args:
        shape: (rows, cols), both odd.
        start: (row, col) open cell position with odd coordinates.
        rng: random.Random instance used for choosing neighbours.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
    """
    rows, cols = shape
    maze = np.full((rows, cols), WALL, dtype=np.uint8)   # maze_map
    visited = np.zeros((rows, cols), dtype=bool)         # maze_state
    maze[start] = PATH
    visited[start] = True
    memory = [start]
    steps = ((-2, 0), (2, 0), (0, -2), (0, 2))
    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in steps:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not visited[n_row, n_col]:
                candidates.append((n_row, n_col))
        if not candidates:
            memory.pop()
            continue
        n_row, n_col = candidates[rng.randrange(len(candidates))]
        maze[(row + n_row) // 2, (col + n_col) // 2] = PATH
        maze[n_row, n_col] = PATH
        visited[n_row, n_col] = True
        memory.append((n_row, n_col))
    return maze
