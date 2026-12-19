"""Randomised Prim maze generation."""

import numpy as np

from config import WALL, PATH

# Cell vector layout (depth 5):
# index 0: visited flag
# index 1: wall up, 2: wall down, 3: wall left, 4: wall right
VISITED = 0
UP, DOWN, LEFT, RIGHT = 1, 2, 3, 4


def _add_frontier(memory, cell_info, i, j):
    """Push edges from visited cell (i, j) to unvisited neighbours."""
    cr, cc = cell_info.shape[:2]
    for di, dj in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        ni, nj = i + di, j + dj
        if 0 <= ni < cr and 0 <= nj < cc and not cell_info[ni, nj, VISITED]:
            memory.append((i, j, ni, nj))


def _open_wall(cell_info, ci, cj, ni, nj):
    """Remove the wall between two adjacent cells (both sides)."""
    di, dj = ni - ci, nj - cj
    if di == 1:
        cell_info[ci, cj, DOWN] = False
        cell_info[ni, nj, UP] = False
    elif di == -1:
        cell_info[ci, cj, UP] = False
        cell_info[ni, nj, DOWN] = False
    elif dj == 1:
        cell_info[ci, cj, RIGHT] = False
        cell_info[ni, nj, LEFT] = False
    else:
        cell_info[ci, cj, LEFT] = False
        cell_info[ni, nj, RIGHT] = False


def _cells_to_maze(cell_info, rows, cols):
    """Convert the cell wall-status structure into a standard 0/1 maze."""
    cr, cc = cell_info.shape[:2]
    maze = np.full((rows, cols), WALL, dtype=np.uint8)
    for i in range(cr):
        for j in range(cc):
            maze[2 * i, 2 * j] = PATH
            if j + 1 < cc and not cell_info[i, j, RIGHT]:
                maze[2 * i, 2 * j + 1] = PATH
            if i + 1 < cr and not cell_info[i, j, DOWN]:
                maze[2 * i + 1, 2 * j] = PATH
    return maze


def generate_prim_maze(rows, cols, start_point, rng=None):
    """Generate a perfect maze with randomised Prim's algorithm.

    Returns:
        (maze_matrix, start_coordinate) with uint8 values 0 (path) / 1 (wall).
    """
    if rng is None:
        rng = np.random.default_rng()
    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2

    cell_info = np.zeros((cell_rows, cell_cols, 5), dtype=bool)
    cell_info[:, :, UP:] = True  # all walls standing initially

    si = min(max(start_point[0] // 2, 0), cell_rows - 1)
    sj = min(max(start_point[1] // 2, 0), cell_cols - 1)

    cell_info[si, sj, VISITED] = True
    memory = []  # frontier edges (from_i, from_j, to_i, to_j)
    _add_frontier(memory, cell_info, si, sj)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, ni, nj = memory.pop()
        if cell_info[ni, nj, VISITED]:
            continue
        _open_wall(cell_info, ci, cj, ni, nj)
        cell_info[ni, nj, VISITED] = True
        _add_frontier(memory, cell_info, ni, nj)

    maze = _cells_to_maze(cell_info, rows, cols)
    return maze, [2 * si, 2 * sj]
