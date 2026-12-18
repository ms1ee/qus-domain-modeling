"""Prim-style maze generation using a per-cell wall state vector."""

import numpy as np

from config import DIRECTIONS


def _add_frontier(cells, row, col, memory):
    """Push all in-grid walls of cell (row, col) onto the frontier memory."""
    cell_rows, cell_cols = cells.shape[0], cells.shape[1]
    for d_index, (d_row, d_col) in enumerate(DIRECTIONS):
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
            memory.append((row, col, d_index))


def generate_prim_maze(rows, cols, start, rng):
    """Generate a perfect maze with randomised Prim's algorithm.

    Each logical cell carries a vector of depth 5:
        index 0 : visited flag
        index 1 : wall up     (1 = closed, 0 = open)
        index 2 : wall down
        index 3 : wall left
        index 4 : wall right

    Parameters
    ----------
    rows, cols : int
        Odd matrix dimensions.
    start : tuple[int, int]
        Starting position in matrix coordinates; must have even row and column.
    rng : random.Random
        Random source used to pick frontier walls.

    Returns
    -------
    (maze_map, cell_state)
        maze_map is the uint8 matrix of 0 (path) and 1 (wall). cell_state is
        the (cell_rows, cell_cols, 5) wall-status vector array.
    """
    cell_rows, cell_cols = (rows + 1) // 2, (cols + 1) // 2
    cells = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cells[:, :, 1:] = 1

    s_row, s_col = start[0] // 2, start[1] // 2
    cells[s_row, s_col, 0] = 1
    memory = []
    _add_frontier(cells, s_row, s_col, memory)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        row, col, d_index = memory.pop()
        d_row, d_col = DIRECTIONS[d_index]
        n_row, n_col = row + d_row, col + d_col
        if not (0 <= n_row < cell_rows and 0 <= n_col < cell_cols):
            continue
        if cells[n_row, n_col, 0]:
            continue
        # Open the wall between the two cells, on both sides.
        cells[row, col, 1 + d_index] = 0
        cells[n_row, n_col, 1 + (d_index ^ 1)] = 0
        cells[n_row, n_col, 0] = 1
        _add_frontier(cells, n_row, n_col, memory)

    maze_map = np.ones((rows, cols), dtype=np.uint8)
    for row in range(cell_rows):
        for col in range(cell_cols):
            m_row, m_col = 2 * row, 2 * col
            if cells[row, col, 0]:
                maze_map[m_row, m_col] = 0
            if cells[row, col, 1] == 0:
                maze_map[m_row - 1, m_col] = 0
            if cells[row, col, 2] == 0:
                maze_map[m_row + 1, m_col] = 0
            if cells[row, col, 3] == 0:
                maze_map[m_row, m_col - 1] = 0
            if cells[row, col, 4] == 0:
                maze_map[m_row, m_col + 1] = 0

    return maze_map, cells
