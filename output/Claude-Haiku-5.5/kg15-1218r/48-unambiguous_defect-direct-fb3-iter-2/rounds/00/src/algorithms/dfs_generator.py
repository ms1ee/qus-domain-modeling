"""DFS (recursive backtracker) maze generation.

The maze is carved on a cell grid. Two structures are maintained:
  - maze_map:   the maze itself (1 = wall, 0 = path)
  - maze_state: visit status for each cell (1 = visited)
A `memory` stack records the DFS state; a random unvisited neighbour is
chosen at each step and the stack is unwound on dead ends (backtracking).
"""
from __future__ import annotations

import random
from typing import Any, Dict, Optional, Tuple

import numpy as np

from config import PATH, WALL
from utils.grid import padded_shape

CELL_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(
    rows: int,
    cols: int,
    start_cell: Tuple[int, int],
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Generate an odd-sized maze internally using DFS carving.

    Args:
        rows: requested number of rows (may be even; one extra internal row is used).
        cols: requested number of columns.
        start_cell: (cell_row, cell_col) index of the cell where carving begins.
        rng: random generator instance for reproducibility.

    Returns:
        (maze_map as uint8 array of shape padded_shape(rows, cols), statistics dict)
    """
    if rng is None:
        rng = random.Random()
    mr, mc = padded_shape(rows, cols)
    cell_rows = (mr - 1) // 2
    cell_cols = (mc - 1) // 2
    s_row, s_col = int(start_cell[0]), int(start_cell[1])
    if not (0 <= s_row < cell_rows and 0 <= s_col < cell_cols):
        raise ValueError(f"start cell {(s_row, s_col)} is outside the cell grid")

    maze_map = np.full((mr, mc), WALL, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    memory = [(s_row, s_col)]
    maze_state[s_row, s_col] = 1
    maze_map[2 * s_row + 1, 2 * s_col + 1] = PATH
    memory_peak = 1

    while memory:
        r, c = memory[-1]
        options = []
        for d_row, d_col in CELL_DIRECTIONS:
            n_row, n_col = r + d_row, c + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and not maze_state[n_row, n_col]:
                options.append((n_row, n_col))
        if not options:
            memory.pop()
            continue
        n_row, n_col = options[rng.randrange(len(options))]
        maze_state[n_row, n_col] = 1
        maze_map[2 * n_row + 1, 2 * n_col + 1] = PATH
        # Open the wall between the current cell and the chosen neighbour.
        maze_map[r + n_row + 1, c + n_col + 1] = PATH
        memory.append((n_row, n_col))
        memory_peak = max(memory_peak, len(memory))

    stats = {
        "cells": int(cell_rows * cell_cols),
        "visited_cells": int(maze_state.sum()),
        "memory_peak": memory_peak,
    }
    return maze_map, stats
