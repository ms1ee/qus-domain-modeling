"""Depth-first (recursive backtracker) maze generation."""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from algorithms.common import cell_grid_shape
from config import NEIGHBOR_OFFSETS, PATH, WALL


def generate_dfs_maze(
    height: int,
    width: int,
    start_cell: List[int],
    rng: random.Random,
) -> np.ndarray:
    """Generate a perfect maze with iterative DFS.

    Args:
        height: Odd matrix height.
        width: Odd matrix width.
        start_cell: Even [row, column] matrix coordinate where carving begins.
        rng: Random source used to pick unvisited neighbours.

    Returns:
        A uint8 numpy.ndarray of shape (height, width) with values 0 and 1.
    """
    maze_map = np.full((height, width), WALL, dtype=np.uint8)
    cell_rows, cell_cols = cell_grid_shape(height, width)

    # maze_state: visit status of each logical cell.
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)
    # memory: DFS stack of cells currently being expanded.
    memory: List[Tuple[int, int]] = []

    sr, sc = start_cell[0] // 2, start_cell[1] // 2
    maze_state[sr, sc] = True
    maze_map[2 * sr, 2 * sc] = PATH
    memory.append((sr, sc))

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not maze_state[nr, nc]:
                candidates.append((nr, nc))
        if not candidates:
            memory.pop()  # backtrack
            continue
        nr, nc = rng.choice(candidates)
        maze_state[nr, nc] = True
        # Open the wall between (r, c) and (nr, nc); its matrix index is r + nr, c + nc.
        maze_map[r + nr, c + nc] = PATH
        maze_map[2 * nr, 2 * nc] = PATH
        memory.append((nr, nc))

    return maze_map
