"""Maze generation using Prim's randomized minimum spanning tree algorithm."""

import time

import numpy as np

from algorithms.common import (
    find_farthest,
    make_generation_result,
    normalize_size,
    snap_start,
)
from config import PASSAGE, WALL

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with Prim's algorithm.

    Args:
        size: int or [rows, cols] maze dimensions (must be >= 3).
        start_point: [row, col] starting cell; defaults to [0, 0].
        seed: optional random seed for reproducible mazes.

    Returns:
        dict with keys maze_matrix (uint8 ndarray of 0/1), start_point,
        end_point (farthest cell from the start) and generation_time.
    """
    t0 = time.perf_counter()
    shape = normalize_size(size)
    start = snap_start(start_point, shape)
    rng = np.random.default_rng(seed)
    rows, cols = shape

    maze_map = np.full(shape, WALL, dtype=np.uint8)  # wall statuses
    visited = np.zeros(shape, dtype=bool)  # visit flags

    # memory holds the opened-wall candidates: (wall_row, wall_col, cell_row, cell_col)
    memory = []

    def add_frontier(row, col):
        for d_row, d_col in _DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not visited[n_row, n_col]:
                memory.append((row + d_row, col + d_col, n_row, n_col))

    s_row, s_col = start
    visited[s_row, s_col] = True
    maze_map[s_row, s_col] = PASSAGE
    add_frontier(s_row, s_col)

    while memory:
        # Randomly pick a wall from memory (swap with last and pop for O(1) removal).
        index = int(rng.integers(len(memory)))
        memory[index], memory[-1] = memory[-1], memory[index]
        w_row, w_col, n_row, n_col = memory.pop()
        if visited[n_row, n_col]:
            continue
        maze_map[w_row, w_col] = PASSAGE
        maze_map[n_row, n_col] = PASSAGE
        visited[n_row, n_col] = True
        add_frontier(n_row, n_col)

    end = find_farthest(maze_map, start)
    return make_generation_result(maze_map, start, end, t0)
