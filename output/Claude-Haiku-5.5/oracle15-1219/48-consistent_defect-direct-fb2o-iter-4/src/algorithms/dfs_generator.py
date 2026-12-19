"""Depth-first (recursive backtracker) maze generation.

Output convention: 1 = path, 0 = wall.
"""

import random
import time

import numpy as np

from algorithms.common import (
    CELL_STEPS,
    OPEN_VALUE,
    WALL_VALUE,
    check_in_bounds,
    farthest_open_cell,
    normalize_point,
    normalize_size,
    to_coordinate_list,
)


def dfs_generate(size, start_point=(0, 0), seed=None):
    """Generate a perfect (acyclic) maze by depth-first expansion from start_point.

    Two matrices are built: maze_map (the maze itself, 0 = wall, 1 = path) and
    maze_state (visit status). A memory list acts as the DFS stack; unvisited
    neighbours are chosen at random. Cells not reachable from the start stay walls.

    Returns a dict with: maze_matrix (uint8), start_point, end_point,
    generation_time (seconds), visited_cells.
    """
    rows, cols = normalize_size(size)
    start = normalize_point(start_point, "start_point")
    check_in_bounds(start, (rows, cols), "start_point")

    rng = random.Random(seed)
    began = time.perf_counter()

    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)
    memory = [start]
    maze_map[start] = OPEN_VALUE
    maze_state[start] = 1

    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in CELL_STEPS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                candidates.append((n_row, n_col))
        if not candidates:
            memory.pop()
            continue
        n_row, n_col = rng.choice(candidates)
        maze_map[(row + n_row) // 2, (col + n_col) // 2] = OPEN_VALUE  # carve the wall between
        maze_map[n_row, n_col] = OPEN_VALUE
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))

    end = farthest_open_cell(maze_map, start)
    elapsed = time.perf_counter() - began

    return {
        "maze_matrix": maze_map,
        "start_point": to_coordinate_list([start])[0],
        "end_point": to_coordinate_list([end])[0],
        "generation_time": elapsed,
        "visited_cells": int(np.count_nonzero(maze_state)),
    }
