"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from algorithms._common import cell_indices
from config import PATH, WALL
from maze_validator import DIRECTIONS


def generate_dfs(rows, cols, start_cell, rng):
    """Generate a perfect maze using randomized DFS.

    Args:
        rows: Matrix row count (maze height).
        cols: Matrix column count (maze width).
        start_cell: (i, j) start position in cell-grid coordinates.
        rng: random.Random instance used for neighbour selection.

    Returns:
        dict: 'maze_matrix' (uint8, 0 path / 1 wall), 'maze_state' (visited
        matrix over cells), 'max_depth' (maximum DFS memory size).
    """
    cells_r = cell_indices(rows)
    cells_c = cell_indices(cols)
    n_r, n_c = len(cells_r), len(cells_c)

    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((n_r, n_c), dtype=np.uint8)

    si, sj = start_cell
    memory = [(si, sj)]  # DFS stack of visited cells
    maze_state[si, sj] = 1
    maze_map[cells_r[si], cells_c[sj]] = PATH
    max_depth = 1

    while memory:
        ci, cj = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < n_r and 0 <= nj < n_c and maze_state[ni, nj] == 0:
                options.append((dr, dc))
        if not options:
            memory.pop()
            continue
        dr, dc = options[rng.randrange(len(options))]
        ni, nj = ci + dr, cj + dc
        # Carve the wall between the current cell and the chosen neighbour.
        maze_map[cells_r[ci] + dr, cells_c[cj] + dc] = PATH
        maze_map[cells_r[ni], cells_c[nj]] = PATH
        maze_state[ni, nj] = 1
        memory.append((ni, nj))
        max_depth = max(max_depth, len(memory))

    return {"maze_matrix": maze_map, "maze_state": maze_state, "max_depth": max_depth}
