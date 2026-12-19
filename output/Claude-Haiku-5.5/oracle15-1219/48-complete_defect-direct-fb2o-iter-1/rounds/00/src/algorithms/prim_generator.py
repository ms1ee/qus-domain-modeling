"""Prim's algorithm maze generation."""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from algorithms.common import cell_grid_shape
from config import NEIGHBOR_OFFSETS, PATH, WALL


def generate_prim_maze(
    height: int,
    width: int,
    start_cell: List[int],
    rng: random.Random,
) -> np.ndarray:
    """Generate a perfect maze with randomised Prim's algorithm.

    Args:
        height: Odd matrix height.
        width: Odd matrix width.
        start_cell: Even [row, column] matrix coordinate where growth begins.
        rng: Random source used to pick frontier walls.

    Returns:
        A uint8 numpy.ndarray of shape (height, width) with values 0 and 1.
    """
    maze_map = np.full((height, width), WALL, dtype=np.uint8)
    cell_rows, cell_cols = cell_grid_shape(height, width)

    # Visit flags for each logical cell.
    visited = [[False] * cell_cols for _ in range(cell_rows)]
    # memory: candidate walls as (from_row, from_col, to_row, to_col) in cell coordinates.
    memory: List[Tuple[int, int, int, int]] = []

    def add_frontier(r: int, c: int) -> None:
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not visited[nr][nc]:
                memory.append((r, c, nr, nc))

    sr, sc = start_cell[0] // 2, start_cell[1] // 2
    visited[sr][sc] = True
    maze_map[2 * sr, 2 * sc] = PATH
    add_frontier(sr, sc)

    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        r, c, nr, nc = memory.pop()
        if visited[nr][nc]:
            continue
        # Open the wall between (r, c) and (nr, nc); its matrix index is r + nr, c + nc.
        maze_map[r + nr, c + nc] = PATH
        visited[nr][nc] = True
        maze_map[2 * nr, 2 * nc] = PATH
        add_frontier(nr, nc)

    return maze_map
