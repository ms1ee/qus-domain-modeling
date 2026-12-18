"""Prim-style maze generation using a list of candidate walls."""
import random

import numpy as np

from algorithms.common import DIRECTIONS, cell_dimensions


def generate(rows, cols, start_point, rng=None):
    """Generate a perfect maze using randomized Prim's algorithm.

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
    visited = np.zeros((cell_rows, cell_cols), dtype=bool)
    memory = []  # candidate walls: (wall_row, wall_col, target_cell_row, target_cell_col)

    def add_frontier(ci, cj):
        for di, dj in DIRECTIONS:
            ni, nj = ci + di, cj + dj
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not visited[ni, nj]:
                memory.append((2 * ci + 1 + di, 2 * cj + 1 + dj, ni, nj))

    si, sj = start_point[0] // 2, start_point[1] // 2
    visited[si, sj] = True
    maze[2 * si + 1, 2 * sj + 1] = 0
    add_frontier(si, sj)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        wr, wc, ti, tj = memory.pop()
        if visited[ti, tj]:
            continue
        visited[ti, tj] = True
        maze[wr, wc] = 0
        maze[2 * ti + 1, 2 * tj + 1] = 0
        add_frontier(ti, tj)

    return maze
