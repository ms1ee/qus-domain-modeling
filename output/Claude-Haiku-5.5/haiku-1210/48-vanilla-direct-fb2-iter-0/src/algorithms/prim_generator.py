"""Randomized Prim maze generation.

Starting from the start cell, the frontier of candidate passages (walls that
separate a visited cell from an unvisited one) is kept in a list. A random
frontier entry is opened each step until no frontier entries remain.
"""

import random

import numpy as np

from algorithms.common import cell_grid_shape, normalize_generation_start, normalize_size

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_prim_maze(size, start_point=None, rng=None):
    """Generate a perfect maze using randomized Prim's algorithm.

    Args:
        size: int or (rows, cols).
        start_point: [row, col] starting position (default [0, 0]).
        rng: optional random.Random instance.

    Returns:
        (maze_map, start_coordinate) where maze_map is a uint8 ndarray of 0/1
        values and start_coordinate is the (row, col) actually used.
    """
    rng = rng if rng is not None else random.Random()
    rows, cols = normalize_size(size)
    start_r, start_c = normalize_generation_start(start_point, rows, cols)
    cell_rows, cell_cols = cell_grid_shape(rows, cols)

    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)  # 1 = visited

    ci, cj = start_r // 2, start_c // 2
    maze_state[ci, cj] = 1
    maze_map[2 * ci, 2 * cj] = 0

    frontier = []  # memory: candidate walls as ((from_cell), (to_cell))

    def add_frontier(i, j):
        for dr, dc in _DIRS:
            ni, nj = i + dr, j + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not maze_state[ni, nj]:
                frontier.append(((i, j), (ni, nj)))

    add_frontier(ci, cj)
    while frontier:
        idx = rng.randrange(len(frontier))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        (ai, aj), (bi, bj) = frontier.pop()
        if maze_state[bi, bj]:
            continue
        maze_state[bi, bj] = 1
        maze_map[ai + bi, aj + bj] = 0
        maze_map[2 * bi, 2 * bj] = 0
        add_frontier(bi, bj)

    return maze_map, (start_r, start_c)
