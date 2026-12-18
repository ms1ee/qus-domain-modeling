"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from algorithms.grid import cell_to_matrix, lattice_layout
from config import MOVE_DIRECTIONS


def generate(rows, cols, start_point, rng):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows: number of matrix rows (>= 1).
        cols: number of matrix columns (>= 1).
        start_point: validated [row, col] start coordinates.
        rng: random.Random instance used for neighbour selection.

    Returns:
        (maze_map, end_point): maze_map is uint8 with 0 = path and 1 = wall;
        end_point is the bottom-right lattice cell as [row, col].
    """
    r0, c0, cell_rows, cell_cols = lattice_layout(rows, cols, start_point)

    # maze_map: maze shape; maze_state: visit status per cell.
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    start_cell = (start_point[0] // 2, start_point[1] // 2)
    maze_map[start_point[0], start_point[1]] = 0
    maze_state[start_cell] = 1

    # memory: DFS stack of visited cells used for backtracking.
    memory = [start_cell]
    while memory:
        c_row, c_col = memory[-1]
        options = []
        for d_row, d_col in MOVE_DIRECTIONS:
            n_row, n_col = c_row + d_row, c_col + d_col
            if (
                0 <= n_row < cell_rows
                and 0 <= n_col < cell_cols
                and maze_state[n_row, n_col] == 0
            ):
                options.append((n_row, n_col))
        if not options:
            memory.pop()
            continue
        n_row, n_col = options[rng.randrange(len(options))]
        p_row, p_col = cell_to_matrix(c_row, c_col, r0, c0)
        q_row, q_col = cell_to_matrix(n_row, n_col, r0, c0)
        maze_map[(p_row + q_row) // 2, (p_col + q_col) // 2] = 0
        maze_map[q_row, q_col] = 0
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))

    end_row, end_col = cell_to_matrix(cell_rows - 1, cell_cols - 1, r0, c0)
    return maze_map, [int(end_row), int(end_col)]
