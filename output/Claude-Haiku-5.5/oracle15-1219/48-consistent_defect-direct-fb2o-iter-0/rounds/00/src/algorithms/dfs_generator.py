"""Depth-first (recursive backtracker) maze generation.

The maze is built on a cell grid: cells live at odd matrix positions and walls
between them live at the positions in between. Carving starts from the cell
nearest to start_point, always moving to a randomly chosen unvisited neighbour
and backtracking through the `memory` stack when stuck. The result is a perfect
maze (acyclic and connected).
"""

import random
import time

import numpy as np

from config import DFS_DEFAULT_START, MAZE_PATH_VALUE, MAZE_WALL_VALUE
from .common import farthest_cell, normalize_size, resolve_cell_start

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(size, start_point=None, seed=None):
    """Generate a maze with DFS.

    Args:
        size: int or (rows, cols) matrix dimensions of the maze.
        start_point: [row, col] starting coordinate (default [0, 0]).
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_matrix (uint8, 0 = path, 1 = wall), start_point,
        end_point and generation_time (seconds).
    """
    rows, cols = normalize_size(size)
    if start_point is None:
        start_point = DFS_DEFAULT_START
    cell_rows, cell_cols = (rows - 1) // 2, (cols - 1) // 2
    ci0, cj0 = resolve_cell_start(start_point, rows, cols)

    rng = random.Random(seed)
    t0 = time.perf_counter()

    maze_map = np.full((rows, cols), MAZE_WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)  # 1 = visited

    maze_state[ci0, cj0] = 1
    maze_map[2 * ci0 + 1, 2 * cj0 + 1] = MAZE_PATH_VALUE
    memory = [(ci0, cj0)]

    while memory:
        ci, cj = memory[-1]
        options = []
        for dr, dc in _DIRECTIONS:
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and maze_state[ni, nj] == 0:
                options.append((dr, dc))
        if not options:
            memory.pop()
            continue
        dr, dc = rng.choice(options)
        ni, nj = ci + dr, cj + dc
        # open the wall between the two cells, then the neighbour cell
        maze_map[2 * ci + 1 + dr, 2 * cj + 1 + dc] = MAZE_PATH_VALUE
        maze_map[2 * ni + 1, 2 * nj + 1] = MAZE_PATH_VALUE
        maze_state[ni, nj] = 1
        memory.append((ni, nj))

    elapsed = time.perf_counter() - t0
    start = [2 * ci0 + 1, 2 * cj0 + 1]
    end = farthest_cell(maze_map, (start[0], start[1]))
    return {
        "maze_matrix": maze_map,
        "start_point": start,
        "end_point": end,
        "generation_time": elapsed,
    }
