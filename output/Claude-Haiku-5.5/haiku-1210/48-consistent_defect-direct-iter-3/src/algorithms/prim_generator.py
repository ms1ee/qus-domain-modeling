"""Prim-style maze generation over a wall-status grid."""

import random

import numpy as np

# Wall indices inside the per-cell vector: [visited, N, E, S, W].
_VISITED = 0
_N, _E, _S, _W = 1, 2, 3, 4
_DI = (-1, 0, 1, 0)  # N, E, S, W row offsets
_DJ = (0, 1, 0, -1)  # N, E, S, W column offsets


def generate_prim_maze(rows, cols, start_cell, rng=None):
    """Generate a perfect maze with Prim's algorithm.

    Args:
        rows, cols: matrix dimensions.
        start_cell: (row, col) cell coordinate with even row and column.
        rng: random.Random instance.

    Returns:
        int32 matrix with 0 for path and 1 for wall.
    """
    if rng is None:
        rng = random.Random()
    cells_r = (rows + 1) // 2
    cells_c = (cols + 1) // 2

    # Cell vector: depth 5 -> visit flag plus the four wall statuses.
    # Walls are True while closed.
    cell_info = np.zeros((cells_r, cells_c, 5), dtype=bool)
    cell_info[:, :, _N:] = True
    visited = cell_info[:, :, _VISITED]

    s_i, s_j = start_cell[0] // 2, start_cell[1] // 2
    visited[s_i, s_j] = True
    memory = []  # frontier walls: (i, j, direction)
    _add_frontier(memory, cell_info, visited, s_i, s_j, cells_r, cells_c)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        i, j, d = memory.pop()
        n_i, n_j = i + _DI[d], j + _DJ[d]
        if visited[n_i, n_j]:
            continue
        opposite = (d + 2) % 4
        cell_info[i, j, d + 1] = False
        cell_info[n_i, n_j, opposite + 1] = False
        visited[n_i, n_j] = True
        _add_frontier(memory, cell_info, visited, n_i, n_j, cells_r, cells_c)

    maze = np.ones((rows, cols), dtype=np.int32)
    for i in range(cells_r):
        for j in range(cells_c):
            maze[2 * i, 2 * j] = 0
            if j + 1 < cells_c and not cell_info[i, j, _E]:
                maze[2 * i, 2 * j + 1] = 0
            if i + 1 < cells_r and not cell_info[i, j, _S]:
                maze[2 * i + 1, 2 * j] = 0
    return maze


def _add_frontier(memory, cell_info, visited, i, j, cells_r, cells_c):
    """Push closed walls of cell (i, j) that lead to unvisited cells."""
    for d in range(4):
        n_i, n_j = i + _DI[d], j + _DJ[d]
        if 0 <= n_i < cells_r and 0 <= n_j < cells_c and not visited[n_i, n_j]:
            if cell_info[i, j, d + 1]:
                memory.append((i, j, d))
