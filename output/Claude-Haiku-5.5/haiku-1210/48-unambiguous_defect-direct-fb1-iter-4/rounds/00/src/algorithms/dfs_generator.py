"""Depth-first (recursive backtracker) maze generator.

Two matrices drive the generation:
  maze_state - boolean visit status for every logical cell
  memory     - stack of cells describing the DFS state (current path)
"""

import numpy as np

from algorithms.common import (
    cell_dims,
    check_start_in_bounds,
    make_wall_grid,
    open_point,
    resolve_size,
    to_point,
)
from config import DEFAULT_START_POINT, DIRECTIONS, PATH


def generate_maze(size, start_point=DEFAULT_START_POINT, rng=None):
    """Generate a perfect maze of shape (rows, columns) using DFS.

    Returns a numpy.ndarray (uint8, 0 = path, 1 = wall). The start point is
    always open and connected to the maze.
    """
    height, width = resolve_size(size)
    start = to_point(start_point, "start_point")
    check_start_in_bounds(start, height, width)
    if rng is None:
        rng = np.random.default_rng()

    cell_rows, cell_cols = cell_dims(height, width)
    maze = make_wall_grid(height, width)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)

    start_cell = (min(start[0] // 2, cell_rows - 1), min(start[1] // 2, cell_cols - 1))
    maze_state[start_cell] = True
    maze[2 * start_cell[0], 2 * start_cell[1]] = PATH
    memory = [start_cell]

    while memory:
        cell_r, cell_c = memory[-1]
        candidates = []
        for d_row, d_col in DIRECTIONS:
            n_r, n_c = cell_r + d_row, cell_c + d_col
            if 0 <= n_r < cell_rows and 0 <= n_c < cell_cols and not maze_state[n_r, n_c]:
                candidates.append((n_r, n_c))
        if not candidates:
            memory.pop()
            continue
        n_r, n_c = candidates[int(rng.integers(len(candidates)))]
        # Knock down the wall between the current cell and the chosen neighbour.
        maze[cell_r + n_r, cell_c + n_c] = PATH
        maze[2 * n_r, 2 * n_c] = PATH
        maze_state[n_r, n_c] = True
        memory.append((n_r, n_c))

    open_point(maze, start)
    return maze
