"""Prim's algorithm maze generation.

Each lattice cell (odd indices) carries a visit flag and four wall statuses
(up, down, left, right). Walls adjacent to the visited region are kept in a
frontier list; a random frontier wall is opened whenever it leads to an
unvisited cell. The opened walls are recorded in `memory`. Finally the wall
status matrix is converted into a standard 0/1 maze matrix.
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

LATTICE_OFFSET = 1
# Wall index layout: 0 = up, 1 = down, 2 = left, 3 = right. idx ^ 1 is the opposite wall.
CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_prim_maze(size, start_point=(1, 1), rng=None):
    """Generate a perfect maze with Prim's algorithm.

    Args:
        size: int or (rows, cols) of the output matrix (at least 2x2).
        start_point: [row, col] where growth starts; snapped to the cell lattice
            (odd indices) if necessary.
        rng: optional random.Random instance for reproducible results.

    Returns:
        (maze_matrix, origin): maze_matrix is an int32 numpy array (0 = path,
        1 = wall) and origin is the (row, col) tuple actually used as start.
    """
    rows, cols = normalize_size(size)
    start = normalize_point(start_point, "start_point")
    check_point_in_bounds((rows, cols), start, "start_point")
    if rows < 2 or cols < 2:
        raise ValueError("PRIM generation requires a maze of at least 2x2")
    rng = rng if rng is not None else random.Random()

    origin = (
        snap_to_lattice(start[0], LATTICE_OFFSET, rows),
        snap_to_lattice(start[1], LATTICE_OFFSET, cols),
    )

    visited = np.zeros((rows, cols), dtype=bool)
    wall_status = np.ones((rows, cols, 4), dtype=bool)  # True = wall present
    memory = []  # opened walls, as pairs of cells
    frontier = []  # candidate walls: (row, col, direction index)

    def add_frontier(cell):
        row, col = cell
        for idx, (d_row, d_col) in enumerate(CELL_STEPS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not visited[n_row, n_col]:
                frontier.append((row, col, idx))

    visited[origin] = True
    add_frontier(origin)

    while frontier:
        pick = rng.randrange(len(frontier))
        frontier[pick], frontier[-1] = frontier[-1], frontier[pick]
        row, col, idx = frontier.pop()
        d_row, d_col = CELL_STEPS[idx]
        n_row, n_col = row + d_row, col + d_col
        if visited[n_row, n_col]:
            continue
        wall_status[row, col, idx] = False
        wall_status[n_row, n_col, idx ^ 1] = False
        memory.append(((row, col), (n_row, n_col)))
        visited[n_row, n_col] = True
        add_frontier((n_row, n_col))

    # Convert the wall status matrix into the standard maze format.
    maze_matrix = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    for row, col in np.argwhere(visited):
        row, col = int(row), int(col)
        maze_matrix[row, col] = PATH_VALUE
        for idx, (d_row, d_col) in enumerate(CELL_STEPS):
            if not wall_status[row, col, idx]:
                maze_matrix[row + d_row // 2, col + d_col // 2] = PATH_VALUE

    return maze_matrix, origin
