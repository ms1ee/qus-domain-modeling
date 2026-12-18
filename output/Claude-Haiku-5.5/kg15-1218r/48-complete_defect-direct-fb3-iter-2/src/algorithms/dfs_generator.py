"""Maze generation using the randomized depth-first search (recursive backtracker)."""

import time

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    find_farthest,
    make_generation_result,
    normalize_size,
    snap_start,
)
from config import PASSAGE, WALL


def generate_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with DFS.

    Args:
        size: int or [rows, cols] maze dimensions (must be >= 3).
        start_point: [row, col] starting cell; defaults to [0, 0].
        seed: optional random seed for reproducible mazes.

    Returns:
        dict with keys maze_matrix (uint8 ndarray of 0/1), start_point,
        end_point (farthest cell from the start) and generation_time.

    Raises:
        TypeError / ValueError on invalid size or start point.
    """
    t0 = time.perf_counter()
    shape = normalize_size(size)
    start = snap_start(start_point, shape)
    rng = np.random.default_rng(seed)
    rows, cols = shape

    # maze_map: wall/passage matrix; maze_state: visit status of each cell.
    maze_map = np.full(shape, WALL, dtype=np.uint8)
    maze_state = np.zeros(shape, dtype=np.uint8)

    s_row, s_col = start
    maze_map[s_row, s_col] = PASSAGE
    maze_state[s_row, s_col] = 1

    # memory is the DFS stack of visited cells that may still be expanded.
    memory = [start]
    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                candidates.append((row + d_row, col + d_col, n_row, n_col))
        if not candidates:
            memory.pop()
            continue
        w_row, w_col, n_row, n_col = candidates[int(rng.integers(len(candidates)))]
        maze_map[w_row, w_col] = PASSAGE
        maze_map[n_row, n_col] = PASSAGE
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))

    end = find_farthest(maze_map, start)
    return make_generation_result(maze_map, start, end, t0)
