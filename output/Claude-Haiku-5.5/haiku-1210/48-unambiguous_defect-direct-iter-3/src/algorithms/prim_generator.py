"""Prim's algorithm based maze generation."""

import random
import time

import numpy as np

from algorithms.grid_utils import (
    CELL_DIRECTIONS,
    PATH_VALUE,
    WALL_VALUE,
    cell_dimensions,
    cell_end_point,
    cell_to_matrix,
    normalize_size,
    snap_start_point,
)

# Depth-5 cell vector layout: [visited, wall_up, wall_down, wall_left, wall_right]
VISITED = 0
WALL_UP = 1
WALL_DOWN = 2
WALL_LEFT = 3
WALL_RIGHT = 4
CELL_DEPTH = 5


def _add_frontier(frontier, cell_state, cell_row, cell_col, cell_rows, cell_cols):
    """Push every wall leading from (cell_row, cell_col) to an unvisited cell."""
    for direction, (d_row, d_col) in enumerate(CELL_DIRECTIONS):
        n_row, n_col = cell_row + d_row, cell_col + d_col
        if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and not cell_state[n_row, n_col, VISITED]:
            frontier.append((cell_row, cell_col, direction))


def wall_status_to_maze(cell_state, rows, cols):
    """Convert the cell wall-status matrix into a standard 0/1 maze matrix."""
    cell_rows, cell_cols = cell_state.shape[0], cell_state.shape[1]
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    for cell_row in range(cell_rows):
        for cell_col in range(cell_cols):
            base_row, base_col = cell_to_matrix(cell_row, cell_col)
            maze[base_row, base_col] = PATH_VALUE
            if cell_col + 1 < cell_cols and not cell_state[cell_row, cell_col, WALL_RIGHT]:
                maze[base_row, base_col + 1] = PATH_VALUE
            if cell_row + 1 < cell_rows and not cell_state[cell_row, cell_col, WALL_DOWN]:
                maze[base_row + 1, base_col] = PATH_VALUE
    return maze


def prim_generate(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with Prim's randomized algorithm.

    Args:
        size: int or (rows, cols) maze dimensions (at least 3).
        start_point: [row, col] requested start; snapped to the nearest passage cell.
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys maze_matrix (uint8, 0=path 1=wall), cell_state (depth-5
        vector per logical cell), start_point, end_point, generation_time,
        algorithm and size.

    Raises:
        TypeError / ValueError for invalid size or start_point.
    """
    rows, cols = normalize_size(size)
    start_cell = snap_start_point(start_point, rows, cols)
    cell_rows, cell_cols = cell_dimensions(rows, cols)
    rng = random.Random(seed)

    began = time.perf_counter()
    cell_state = np.zeros((cell_rows, cell_cols, CELL_DEPTH), dtype=bool)
    cell_state[:, :, WALL_UP:] = True  # every wall starts closed

    cell_state[start_cell[0], start_cell[1], VISITED] = True
    frontier = []  # memory of candidate walls: (cell_row, cell_col, direction)
    _add_frontier(frontier, cell_state, start_cell[0], start_cell[1], cell_rows, cell_cols)

    while frontier:
        index = rng.randrange(len(frontier))
        frontier[index], frontier[-1] = frontier[-1], frontier[index]
        cur_row, cur_col, direction = frontier.pop()
        d_row, d_col = CELL_DIRECTIONS[direction]
        n_row, n_col = cur_row + d_row, cur_col + d_col
        if cell_state[n_row, n_col, VISITED]:
            continue
        cell_state[cur_row, cur_col, WALL_UP + direction] = False
        cell_state[n_row, n_col, WALL_UP + (direction ^ 1)] = False
        cell_state[n_row, n_col, VISITED] = True
        _add_frontier(frontier, cell_state, n_row, n_col, cell_rows, cell_cols)

    maze_map = wall_status_to_maze(cell_state, rows, cols)
    elapsed = time.perf_counter() - began
    return {
        "maze_matrix": maze_map,
        "cell_state": cell_state,
        "start_point": list(cell_to_matrix(*start_cell)),
        "end_point": cell_end_point(cell_rows, cell_cols),
        "generation_time": float(elapsed),
        "algorithm": "prim",
        "size": [rows, cols],
    }
