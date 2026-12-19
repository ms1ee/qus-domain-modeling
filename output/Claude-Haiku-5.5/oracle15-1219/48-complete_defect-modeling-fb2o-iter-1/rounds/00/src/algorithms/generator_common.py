"""Shared helpers for grid-based maze generation.

A maze with ``cell_count`` cells per side is stored as a matrix of shape
(2*cell_count+1, 2*cell_count+1). Cell (r, c) lives at matrix position
(2r+1, 2c+1); odd/even positions in between are passages and pillars.
Value 0 means open, value 1 means wall.
"""

import numpy as np

from config import MAZE_PATH_VALUE, MAZE_WALL_VALUE

CELL_NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def create_wall_grid(cell_count):
    """Return a fully walled uint8 matrix for the given cell count."""
    side = 2 * cell_count + 1
    return np.full((side, side), MAZE_WALL_VALUE, dtype=np.uint8)


def cell_to_matrix(cell):
    """Convert cell coordinates (r, c) into matrix coordinates (2r+1, 2c+1)."""
    return (2 * cell[0] + 1, 2 * cell[1] + 1)


def cell_neighbors(cell, cell_count):
    """Return in-bounds cell neighbours (one cell step away)."""
    row, col = cell
    result = []
    for d_row, d_col in CELL_NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < cell_count and 0 <= n_col < cell_count:
            result.append((n_row, n_col))
    return result


def carve_passage(maze, cell_a, cell_b):
    """Open both cells and the wall segment between two adjacent cells."""
    m_a = cell_to_matrix(cell_a)
    m_b = cell_to_matrix(cell_b)
    maze[m_a[0], m_a[1]] = MAZE_PATH_VALUE
    maze[m_b[0], m_b[1]] = MAZE_PATH_VALUE
    maze[(m_a[0] + m_b[0]) // 2, (m_a[1] + m_b[1]) // 2] = MAZE_PATH_VALUE
