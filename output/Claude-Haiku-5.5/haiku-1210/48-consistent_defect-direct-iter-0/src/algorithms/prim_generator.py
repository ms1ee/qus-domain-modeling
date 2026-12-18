"""Prim's algorithm maze generation.

Each cell is stored in a structure with a visit flag and four wall statuses
(north, east, south, west). Walls on the frontier are kept in a memory list
and opened in random order, which yields a perfect maze. The wall status
grid is then converted into a standard 0/1 matrix where cells sit at odd
matrix indices ([1,1], [1,3], ...).
"""

import random

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE


def _snap_to_odd(value, limit):
    """Move a matrix index to the nearest odd index that is inside the matrix."""
    if value % 2 == 1:
        return value
    if value + 1 < limit:
        return value + 1
    return value - 1


def generate(rows, cols, start_point=(1, 1), rng=None):
    """Generate a perfect maze with Prim's algorithm.

    Returns:
        (maze_matrix int32 array, start tuple, end tuple)
    """
    rng = rng if rng is not None else random.Random()
    cell_rows = rows // 2
    cell_cols = cols // 2
    if cell_rows < 1 or cell_cols < 1:
        raise ValueError(f"PRIM generation needs at least 3x3 space, got {(rows, cols)}")

    start_row = _snap_to_odd(int(start_point[0]), rows)
    start_col = _snap_to_odd(int(start_point[1]), cols)
    start_cell = ((start_row - 1) // 2, (start_col - 1) // 2)

    # Cell structure: visit flags (2-D) and wall statuses (2-D x 4 directions).
    walls = np.ones((cell_rows, cell_cols, 4), dtype=bool)
    visited = np.zeros((cell_rows, cell_cols), dtype=bool)
    depth = np.zeros((cell_rows, cell_cols), dtype=np.int64)

    frontier = []

    def add_frontier(cell):
        for direction, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = cell[0] + d_row, cell[1] + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
                frontier.append((cell[0], cell[1], direction))

    visited[start_cell] = True
    add_frontier(start_cell)

    memory = []  # opened walls, recorded in opening order
    deepest = start_cell
    while frontier:
        index = rng.randrange(len(frontier))
        frontier[index], frontier[-1] = frontier[-1], frontier[index]
        row, col, direction = frontier.pop()
        d_row, d_col = DIRECTIONS[direction]
        n_row, n_col = row + d_row, col + d_col
        if visited[n_row, n_col]:
            continue
        walls[row, col, direction] = False
        walls[n_row, n_col, (direction + 2) % 4] = False
        visited[n_row, n_col] = True
        depth[n_row, n_col] = depth[row, col] + 1
        memory.append((row, col, direction))
        add_frontier((n_row, n_col))
        if depth[n_row, n_col] > depth[deepest]:
            deepest = (n_row, n_col)

    # Convert wall status grid into the standard matrix.
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    for row in range(cell_rows):
        for col in range(cell_cols):
            m_row, m_col = 2 * row + 1, 2 * col + 1
            maze_map[m_row, m_col] = PATH_VALUE
            for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                if not walls[row, col, direction]:
                    maze_map[m_row + d_row, m_col + d_col] = PATH_VALUE

    start = (2 * start_cell[0] + 1, 2 * start_cell[1] + 1)
    end = (2 * deepest[0] + 1, 2 * deepest[1] + 1)
    return maze_map, start, end
