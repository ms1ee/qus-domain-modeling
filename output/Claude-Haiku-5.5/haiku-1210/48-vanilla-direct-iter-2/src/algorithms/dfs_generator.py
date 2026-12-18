"""Depth-first (recursive backtracker) maze generation.

Produces a perfect maze: acyclic and fully connected.
"""

import random
from typing import Optional, Sequence, Tuple

import numpy as np

from algorithms.common import DIRECTIONS, cell_grid_dims, snap_to_cell


def generate_dfs_maze(
    rows: int,
    cols: int,
    start_point: Sequence[int] = (0, 0),
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, Tuple[int, int], Tuple[int, int]]:
    """Generate a maze with the DFS algorithm.

    Returns ``(maze_matrix, start, end)`` where ``maze_matrix`` is uint8 with
    values 0/1, ``start`` is the matrix coordinate of the (snapped) start cell
    and ``end`` is the matrix coordinate of the bottom-right cell.
    """
    rng = rng if rng is not None else random.Random()
    n_rows, n_cols = cell_grid_dims(rows, cols)
    s_row, s_col = snap_to_cell(rows, cols, start_point, "start_point")

    maze = np.ones((rows, cols), dtype=np.uint8)
    # maze_state: visit status of every logical cell.
    maze_state = np.zeros((n_rows, n_cols), dtype=np.uint8)
    # memory: DFS stack of cells that are currently being expanded.
    memory = [(s_row, s_col)]
    maze_state[s_row, s_col] = 1
    maze[2 * s_row, 2 * s_col] = 0

    while memory:
        c_row, c_col = memory[-1]
        unvisited = []
        for d_row, d_col in DIRECTIONS:
            n_r, n_c = c_row + d_row, c_col + d_col
            if 0 <= n_r < n_rows and 0 <= n_c < n_cols and maze_state[n_r, n_c] == 0:
                unvisited.append((n_r, n_c))
        if not unvisited:
            memory.pop()  # backtrack
            continue
        n_r, n_c = rng.choice(unvisited)
        maze_state[n_r, n_c] = 1
        maze[2 * n_r, 2 * n_c] = 0
        maze[c_row + n_r, c_col + n_c] = 0  # open the passage between the two cells
        memory.append((n_r, n_c))

    start = (2 * s_row, 2 * s_col)
    end = (2 * (n_rows - 1), 2 * (n_cols - 1))
    return maze, start, end
