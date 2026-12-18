"""Randomised Prim maze generation based on a wall-status matrix.

Each cell of the lattice has a depth-3 vector: [visited flag, east wall status,
south wall status]. A wall status of 1 means the wall is closed. The west and
north walls of a cell are the east and south walls of its neighbours, so all
four wall statuses are represented. The wall-status matrix is converted to the
standard 0/1 maze matrix at the end.
"""

import numpy as np

from config import PATH_VALUE, WALL_VALUE
from utils.grid import lattice_end_point

VISITED = 0
EAST = 1
SOUTH = 2


def _add_frontier(cell_info, row, col, frontier):
    """Push the closed walls of (row, col) that lead to unvisited cells."""
    rows, cols = cell_info.shape[0], cell_info.shape[1]
    candidates = []
    if col + 2 < cols:
        candidates.append((row, col, EAST, row, col + 2))
    if col - 2 >= 0:
        candidates.append((row, col - 2, EAST, row, col - 2))
    if row + 2 < rows:
        candidates.append((row, col, SOUTH, row + 2, col))
    if row - 2 >= 0:
        candidates.append((row - 2, col, SOUTH, row - 2, col))
    for w_row, w_col, channel, t_row, t_col in candidates:
        if cell_info[t_row, t_col, VISITED] == 0:
            frontier.append((w_row, w_col, channel))


def generate(rows, cols, start, rng):
    """Generate a perfect maze with randomised Prim's algorithm.

    Returns (maze_matrix int32 with 0 path / 1 wall, end_point).
    """
    s_row, s_col = start
    cell_info = np.zeros((rows, cols, 3), dtype=np.uint8)
    cell_info[:, :, EAST] = 1
    cell_info[:, :, SOUTH] = 1
    cell_info[s_row, s_col, VISITED] = 1

    frontier = []  # memory of candidate walls
    _add_frontier(cell_info, s_row, s_col, frontier)

    while frontier:
        idx = int(rng.integers(len(frontier)))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        w_row, w_col, channel = frontier.pop()
        if channel == EAST:
            t_row, t_col = w_row, w_col + 2
        else:
            t_row, t_col = w_row + 2, w_col
        src_visited = cell_info[w_row, w_col, VISITED]
        tgt_visited = cell_info[t_row, t_col, VISITED]
        if src_visited == tgt_visited:
            continue  # both sides already in the maze: opening would create a cycle
        new_row, new_col = (t_row, t_col) if src_visited else (w_row, w_col)
        cell_info[w_row, w_col, channel] = 0
        cell_info[new_row, new_col, VISITED] = 1
        _add_frontier(cell_info, new_row, new_col, frontier)

    # Convert the wall-status matrix into the standard maze format.
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    lat_rows = np.arange(s_row % 2, rows, 2)
    lat_cols = np.arange(s_col % 2, cols, 2)
    maze[np.ix_(lat_rows, lat_cols)] = PATH_VALUE
    for row in lat_rows:
        for col in lat_cols:
            row_i, col_i = int(row), int(col)
            if cell_info[row_i, col_i, EAST] == 0:
                maze[row_i, col_i + 1] = PATH_VALUE
            if cell_info[row_i, col_i, SOUTH] == 0:
                maze[row_i + 1, col_i] = PATH_VALUE

    return maze, lattice_end_point(rows, cols, start)
