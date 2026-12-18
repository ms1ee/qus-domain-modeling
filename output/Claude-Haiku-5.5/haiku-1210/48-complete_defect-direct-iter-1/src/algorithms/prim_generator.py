"""Prim's algorithm based maze generation."""

import random
import time

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    cell_grid_shape,
    error_generation_result,
    make_generation_result,
    normalize_size,
    parse_point,
)

ALGORITHM = "prim"
CELL_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_prim(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze using randomized Prim's algorithm.

    Args:
        size: int or (rows, cols) maze dimensions.
        start_point: [row, col] starting position (snapped to the enclosing cell
            if it lies on a wall position).
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys success, error, algorithm, maze_matrix (uint8, values 0/1),
        start_point, end_point, generation_time, size and statistics.
    """
    try:
        rows, cols = normalize_size(size)
        start = parse_point(
            start_point if start_point is not None else (0, 0),
            "start_point",
            (rows, cols),
        )
    except (TypeError, ValueError) as exc:
        return error_generation_result(ALGORITHM, str(exc))

    rng = random.Random(seed)
    t0 = time.perf_counter()

    n_r, n_c = cell_grid_shape(rows, cols)
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    # Visit flags for each logical cell (the "vector" of visit status).
    visited = np.zeros((n_r, n_c), dtype=bool)
    # memory: list of candidate walls, each (from_cell_i, from_cell_j, to_cell_i, to_cell_j)
    memory = []

    def add_walls(ci, cj):
        for di, dj in CELL_OFFSETS:
            ni, nj = ci + di, cj + dj
            if 0 <= ni < n_r and 0 <= nj < n_c and not visited[ni, nj]:
                memory.append((ci, cj, ni, nj))

    si, sj = start[0] // 2, start[1] // 2
    visited[si, sj] = True
    maze_map[2 * si, 2 * sj] = PATH_VALUE
    add_walls(si, sj)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, ni, nj = memory.pop()
        if visited[ni, nj]:
            continue
        visited[ni, nj] = True
        maze_map[ci + ni, cj + nj] = PATH_VALUE  # open the wall
        maze_map[2 * ni, 2 * nj] = PATH_VALUE
        add_walls(ni, nj)

    start_matrix = (2 * si, 2 * sj)
    end_matrix = (2 * (n_r - 1), 2 * (n_c - 1))
    elapsed = time.perf_counter() - t0
    return make_generation_result(
        ALGORITHM, maze_map, start_matrix, end_matrix, elapsed, (rows, cols)
    )
