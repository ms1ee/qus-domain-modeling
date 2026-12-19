"""Prim's algorithm maze generation."""

import time

import numpy as np

from algorithms.common import cell_to_matrix, new_maze_matrix, normalize_point, normalize_size
from config import DIRECTIONS, PATH


def generate_prim_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze using randomized Prim's algorithm.

    Each cell is described by a depth-5 vector:
    [visited, wall_up, wall_down, wall_left, wall_right] (1 = wall present).
    The frontier list in `memory` holds candidate edges (from, to).
    Returns a dict like generate_dfs_maze.
    """
    rows, cols = normalize_size(size)
    start_row, start_col = normalize_point(start_point, rows, cols)
    rng = np.random.default_rng(seed)

    t0 = time.perf_counter()
    cell_info = np.zeros((rows, cols, 5), dtype=np.int8)
    cell_info[:, :, 1:] = 1
    memory = []  # frontier edges (from_row, from_col, to_row, to_col)

    def mark_frontier(row, col):
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not cell_info[n_row, n_col, 0]:
                memory.append((row, col, n_row, n_col))

    cell_info[start_row, start_col, 0] = 1
    mark_frontier(start_row, start_col)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        f_row, f_col, t_row, t_col = memory.pop()
        if cell_info[t_row, t_col, 0]:
            continue
        direction = DIRECTIONS.index((t_row - f_row, t_col - f_col))
        cell_info[f_row, f_col, direction + 1] = 0
        cell_info[t_row, t_col, (direction ^ 1) + 1] = 0
        cell_info[t_row, t_col, 0] = 1
        mark_frontier(t_row, t_col)

    # Convert the wall-status vectors into the standard matrix format.
    maze = new_maze_matrix(rows, cols)
    for row in range(rows):
        for col in range(cols):
            m_row, m_col = 2 * row + 1, 2 * col + 1
            maze[m_row, m_col] = PATH
            for d, (d_row, d_col) in enumerate(DIRECTIONS):
                if cell_info[row, col, d + 1] == 0:
                    maze[m_row + d_row, m_col + d_col] = PATH
    elapsed = time.perf_counter() - t0

    return {
        "maze_matrix": maze,
        "generation_time": elapsed,
        "start_point": list(cell_to_matrix((start_row, start_col))),
        "end_point": list(cell_to_matrix((rows - 1, cols - 1))),
    }
