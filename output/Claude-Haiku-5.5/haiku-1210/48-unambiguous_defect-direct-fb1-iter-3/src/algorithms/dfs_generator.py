"""Depth-first (recursive backtracker) maze generation."""

import time

import numpy as np

from config import PATH_VALUE, WALL_VALUE
from grid_utils import cell_dims, cell_to_grid, snap_to_cell

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate(rows, cols, start_point, rng):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows, cols: matrix dimensions.
        start_point: grid [row, col] start, snapped to the nearest cell.
        rng: numpy random Generator.

    Returns dict with maze_matrix (uint8, 0 = path, 1 = wall), start_point
    (grid coordinates actually used) and generation_time (seconds).
    """
    started = time.perf_counter()
    cell_rows, cell_cols = cell_dims(rows, cols)
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)  # visit status

    start_cell = snap_to_cell(rows, cols, start_point)
    maze_state[start_cell] = 1
    maze_map[cell_to_grid(start_cell)] = PATH_VALUE
    memory = [start_cell]  # DFS stack of visited cells

    while memory:
        row, col = memory[-1]
        options = []
        for d_row, d_col in _DIRECTIONS:
            n_row = row + d_row
            n_col = col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and maze_state[n_row, n_col] == 0:
                options.append((d_row, d_col))
        if not options:
            memory.pop()
            continue
        d_row, d_col = options[int(rng.integers(len(options)))]
        n_row = row + d_row
        n_col = col + d_col
        g_row, g_col = cell_to_grid((row, col))
        maze_map[g_row + d_row, g_col + d_col] = PATH_VALUE  # carve the wall between
        maze_map[cell_to_grid((n_row, n_col))] = PATH_VALUE
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))

    elapsed = time.perf_counter() - started
    return {
        "maze_matrix": maze_map,
        "start_point": list(cell_to_grid(start_cell)),
        "generation_time": elapsed,
    }
