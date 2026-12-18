"""Depth-first (recursive backtracker) maze generation.

The maze is built on a lattice of cells located at even indices. Each carve
removes the wall between the current cell and a randomly chosen unvisited
neighbouring cell. A `memory` stack records the DFS states, which guarantees
that the resulting maze is acyclic and connected.
"""

import random

import numpy as np

from algorithms.common import (
    check_point_in_bounds,
    normalize_point,
    normalize_size,
    snap_to_lattice,
)
from config import PATH_VALUE, WALL_VALUE

LATTICE_OFFSET = 0
CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(size, start_point=(0, 0), rng=None):
    """Generate a perfect maze with DFS.

    Args:
        size: int or (rows, cols) of the output matrix.
        start_point: [row, col] where carving starts; snapped to the cell lattice
            (even indices) if necessary.
        rng: optional random.Random instance for reproducible results.

    Returns:
        (maze_map, origin): maze_map is a uint8 numpy array (0 = path, 1 = wall)
        and origin is the (row, col) tuple actually used as the starting cell.
    """
    rows, cols = normalize_size(size)
    start = normalize_point(start_point, "start_point")
    check_point_in_bounds((rows, cols), start, "start_point")
    rng = rng if rng is not None else random.Random()

    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)  # 0 = unvisited, 1 = visited

    origin = (
        snap_to_lattice(start[0], LATTICE_OFFSET, rows),
        snap_to_lattice(start[1], LATTICE_OFFSET, cols),
    )
    maze_map[origin] = PATH_VALUE
    maze_state[origin] = 1
    memory = [origin]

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
        wall_row, wall_col = (row + n_row) // 2, (col + n_col) // 2
        maze_map[wall_row, wall_col] = PATH_VALUE
        maze_map[n_row, n_col] = PATH_VALUE
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))

    return maze_map, origin
