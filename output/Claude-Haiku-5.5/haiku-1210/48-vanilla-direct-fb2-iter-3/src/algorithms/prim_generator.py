"""Prim's algorithm maze generation."""

import numpy as np

from algorithms.common import cell_grid_shape

# Offsets for up, down, left, right.
OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE = (1, 0, 3, 2)

# Per-cell vector of depth 5:
#   channel 0: visit flag
#   channel 1: wall to the up neighbour
#   channel 2: wall to the down neighbour
#   channel 3: wall to the left neighbour
#   channel 4: wall to the right neighbour
VISITED = 0
DEPTH = 5


def _add_frontier_walls(cells, memory, row, col):
    """Push walls from cell (row, col) that lead to unvisited in-bounds cells."""
    cell_rows, cell_cols = cells.shape[:2]
    for d_index, (d_row, d_col) in enumerate(OFFSETS):
        n_row, n_col = row + d_row, col + d_col
        if (0 <= n_row < cell_rows and 0 <= n_col < cell_cols
                and not cells[n_row, n_col, VISITED]):
            memory.append((row, col, d_index))


def _cells_to_matrix(cells, shape):
    """Convert the wall-status vector grid into a 0/1 maze matrix."""
    rows, cols = shape
    cell_rows, cell_cols = cells.shape[:2]
    maze = np.ones((rows, cols), dtype=np.uint8)
    maze[0::2, 0::2] = 0
    for row in range(cell_rows):
        for col in range(cell_cols):
            if col + 1 < cell_cols and cells[row, col, 4] == 0:
                maze[2 * row, 2 * col + 1] = 0
            if row + 1 < cell_rows and cells[row, col, 2] == 0:
                maze[2 * row + 1, 2 * col] = 0
    return maze


def generate_prim_maze(shape, start_cell, rng):
    """Generate a perfect maze using Prim's algorithm.

    Args:
        shape: ``(rows, cols)`` odd matrix shape.
        start_cell: ``(cell_row, cell_col)`` logical cell where growth starts.
        rng: a ``random.Random`` instance used to pick frontier walls.

    Returns:
        uint8 numpy array of shape ``shape`` with values 0 (path) and 1 (wall).
    """
    cell_rows, cell_cols = cell_grid_shape(shape)
    cells = np.zeros((cell_rows, cell_cols, DEPTH), dtype=np.uint8)
    cells[:, :, 1:] = 1  # every wall starts closed

    s_row, s_col = start_cell
    cells[s_row, s_col, VISITED] = 1

    # memory holds the opened-candidate walls as (row, col, direction index).
    memory = []
    _add_frontier_walls(cells, memory, s_row, s_col)

    while memory:
        pick = rng.randrange(len(memory))
        memory[pick], memory[-1] = memory[-1], memory[pick]
        row, col, d_index = memory.pop()
        d_row, d_col = OFFSETS[d_index]
        n_row, n_col = row + d_row, col + d_col
        if cells[n_row, n_col, VISITED]:
            continue
        # Open the wall on both sides and visit the new cell.
        cells[row, col, d_index + 1] = 0
        cells[n_row, n_col, OPPOSITE[d_index] + 1] = 0
        cells[n_row, n_col, VISITED] = 1
        _add_frontier_walls(cells, memory, n_row, n_col)

    return _cells_to_matrix(cells, shape)
