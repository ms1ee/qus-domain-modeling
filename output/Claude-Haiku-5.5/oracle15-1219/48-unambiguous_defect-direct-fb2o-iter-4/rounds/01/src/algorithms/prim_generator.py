"""Prim's algorithm maze generation."""

import numpy as np

from algorithms._common import cell_indices
from config import PATH, WALL
from maze_validator import DIRECTIONS

# Channels of the per-cell information vector (depth 5).
VISITED = 0
NORTH = 1
SOUTH = 2
WEST = 3
EAST = 4

WALL_CHANNEL = {(-1, 0): NORTH, (1, 0): SOUTH, (0, -1): WEST, (0, 1): EAST}


def _push_frontier(frontier, info, i, j):
    """Add candidate edges from cell (i, j) to unvisited neighbours."""
    n_r, n_c = info.shape[0], info.shape[1]
    for dr, dc in DIRECTIONS:
        ni, nj = i + dr, j + dc
        if 0 <= ni < n_r and 0 <= nj < n_c and not info[ni, nj, VISITED]:
            frontier.append((i, j, dr, dc))


def generate_prim(rows, cols, start_cell, rng):
    """Generate a perfect maze using randomized Prim's algorithm.

    Each cell carries a depth-5 vector: [visited, north wall, south wall,
    west wall, east wall]. The frontier list is kept in 'memory'. The wall
    status grid is finally converted into a standard 0/1 maze matrix.

    Args:
        rows: Matrix row count.
        cols: Matrix column count.
        start_cell: (i, j) start position in cell-grid coordinates.
        rng: random.Random instance.

    Returns:
        dict: 'maze_matrix', 'maze_state' (visited flags), 'wall_status'
        (cell info array), 'carved_passages' (number of carved walls).
    """
    cells_r = cell_indices(rows)
    cells_c = cell_indices(cols)
    n_r, n_c = len(cells_r), len(cells_c)

    info = np.zeros((n_r, n_c, 5), dtype=np.uint8)
    info[:, :, NORTH:] = 1  # every wall present initially

    si, sj = start_cell
    info[si, sj, VISITED] = 1
    memory = []  # frontier edges (from_i, from_j, dr, dc)
    _push_frontier(memory, info, si, sj)
    carved = 0

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, dr, dc = memory.pop()
        ni, nj = ci + dr, cj + dc
        if info[ni, nj, VISITED]:
            continue
        info[ci, cj, WALL_CHANNEL[(dr, dc)]] = 0
        info[ni, nj, WALL_CHANNEL[(-dr, -dc)]] = 0
        info[ni, nj, VISITED] = 1
        carved += 1
        _push_frontier(memory, info, ni, nj)

    # Convert the wall status grid into the standard maze matrix.
    maze = np.full((rows, cols), WALL, dtype=np.uint8)
    for i in range(n_r):
        for j in range(n_c):
            r, c = cells_r[i], cells_c[j]
            maze[r, c] = PATH
            if info[i, j, NORTH] == 0:
                maze[r - 1, c] = PATH
            if info[i, j, SOUTH] == 0:
                maze[r + 1, c] = PATH
            if info[i, j, WEST] == 0:
                maze[r, c - 1] = PATH
            if info[i, j, EAST] == 0:
                maze[r, c + 1] = PATH

    return {
        "maze_matrix": maze,
        "maze_state": info[:, :, VISITED].copy(),
        "wall_status": info,
        "carved_passages": carved,
    }
