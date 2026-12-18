"""Depth-first (recursive backtracker) maze generation."""
import random

import numpy as np

from algorithms.common import DIRECTIONS, cell_dimensions


def generate(rows, cols, start_point, rng=None):
    """Generate a perfect maze using randomized DFS.

    Args:
        rows: Matrix row count.
        cols: Matrix column count.
        start_point: Matrix (row, col) start, already snapped to a cell.
        rng: Optional random.Random instance.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (open) and 1 (wall).
    """
    rng = rng if rng is not None else random.Random()
    cell_rows, cell_cols = cell_dimensions(rows, cols)
    maze = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)

    si, sj = start_point[0] // 2, start_point[1] // 2
    maze_state[si, sj] = True
    maze[2 * si + 1, 2 * sj + 1] = 0
    memory = [(si, sj)]

    while memory:
        ci, cj = memory[-1]
        candidates = []
        for di, dj in DIRECTIONS:
            ni, nj = ci + di, cj + dj
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not maze_state[ni, nj]:
                candidates.append((ni, nj, di, dj))
        if not candidates:
            memory.pop()
            continue
        ni, nj, di, dj = rng.choice(candidates)
        maze_state[ni, nj] = True
        maze[2 * ci + 1 + di, 2 * cj + 1 + dj] = 0
        maze[2 * ni + 1, 2 * nj + 1] = 0
        memory.append((ni, nj))

    return maze
