"""Prim-based maze generation using a wall vector representation."""

import numpy as np

from algorithms.grid import cell_to_matrix, lattice_layout
from config import MOVE_DIRECTIONS

# Per-cell state vector of depth 5:
#   index 0: visited flag
#   index 1..4: wall status for up, down, left, right (1 = closed, 0 = open)
VISITED = 0


def generate(rows, cols, start_point, rng):
    """Generate a perfect maze with randomized Prim's algorithm.

    Args:
        rows: number of matrix rows (>= 1).
        cols: number of matrix columns (>= 1).
        start_point: validated [row, col] start coordinates.
        rng: random.Random instance used for wall selection.

    Returns:
        (maze_matrix, end_point): maze_matrix is int32 with 0 = path and 1 = wall;
        end_point is the bottom-right lattice cell as [row, col].
    """
    r0, c0, cell_rows, cell_cols = lattice_layout(rows, cols, start_point)

    cell_state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cell_state[:, :, 1:] = 1  # all walls closed initially

    start_cell = (start_point[0] // 2, start_point[1] // 2)
    cell_state[start_cell[0], start_cell[1], VISITED] = 1

    # memory: list of opened-candidate walls as (cell_row, cell_col, direction).
    memory = []

    def add_walls(c_row, c_col):
        for d_idx, (d_row, d_col) in enumerate(MOVE_DIRECTIONS):
            n_row, n_col = c_row + d_row, c_col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
                memory.append((c_row, c_col, d_idx))

    add_walls(*start_cell)
    while memory:
        idx = rng.randrange(len(memory))
        c_row, c_col, d_idx = memory[idx]
        memory[idx] = memory[-1]
        memory.pop()

        d_row, d_col = MOVE_DIRECTIONS[d_idx]
        n_row, n_col = c_row + d_row, c_col + d_col
        if cell_state[n_row, n_col, VISITED]:
            continue
        cell_state[c_row, c_col, d_idx + 1] = 0
        cell_state[n_row, n_col, (d_idx ^ 1) + 1] = 0
        cell_state[n_row, n_col, VISITED] = 1
        add_walls(n_row, n_col)

    # Convert the wall-status structure into the standard maze matrix.
    maze_matrix = np.ones((rows, cols), dtype=np.int32)
    down_channel = 2   # direction index 1 (down) + 1
    right_channel = 4  # direction index 3 (right) + 1
    for c_row in range(cell_rows):
        for c_col in range(cell_cols):
            p_row, p_col = cell_to_matrix(c_row, c_col, r0, c0)
            maze_matrix[p_row, p_col] = 0
            if (
                c_row + 1 < cell_rows
                and cell_state[c_row, c_col, down_channel] == 0
            ):
                q_row, q_col = cell_to_matrix(c_row + 1, c_col, r0, c0)
                maze_matrix[(p_row + q_row) // 2, p_col] = 0
            if (
                c_col + 1 < cell_cols
                and cell_state[c_row, c_col, right_channel] == 0
            ):
                q_row, q_col = cell_to_matrix(c_row, c_col + 1, r0, c0)
                maze_matrix[p_row, (p_col + q_col) // 2] = 0

    end_row, end_col = cell_to_matrix(cell_rows - 1, cell_cols - 1, r0, c0)
    return maze_matrix, [int(end_row), int(end_col)]
