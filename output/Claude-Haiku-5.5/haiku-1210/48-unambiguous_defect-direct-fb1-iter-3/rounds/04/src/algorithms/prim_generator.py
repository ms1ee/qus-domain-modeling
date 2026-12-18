"""PRIM-based maze generation."""

import time

import numpy as np

from config import PATH_VALUE, WALL_VALUE
from grid_utils import cell_dims, cell_to_grid, snap_to_cell

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # N, S, W, E


def _add_frontier(state, cell, memory):
    """Push every wall leaving the given cell towards an unvisited neighbour."""
    row, col = cell
    cell_rows, cell_cols = state.shape[0], state.shape[1]
    for direction, (d_row, d_col) in enumerate(_DIRECTIONS):
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and not state[n_row, n_col, 0]:
            memory.append((row, col, direction))


def generate(rows, cols, start_point, rng):
    """Generate a perfect maze with the PRIM algorithm.

    Each logical cell has a 5-element state vector:
      index 0: visited flag
      index 1..4: wall present in N, S, W, E direction (1 = wall, 0 = open)

    Returns dict with maze_matrix (uint8, 0 = path, 1 = wall), start_point
    (grid coordinates actually used) and generation_time (seconds).
    """
    started = time.perf_counter()
    cell_rows, cell_cols = cell_dims(rows, cols)
    state = np.ones((cell_rows, cell_cols, 5), dtype=np.uint8)
    state[:, :, 0] = 0

    start_cell = snap_to_cell(rows, cols, start_point)
    state[start_cell[0], start_cell[1], 0] = 1
    memory = []  # frontier list of (cell_row, cell_col, direction)
    _add_frontier(state, start_cell, memory)

    while memory:
        index = int(rng.integers(len(memory)))
        memory[index], memory[-1] = memory[-1], memory[index]
        row, col, direction = memory.pop()
        d_row, d_col = _DIRECTIONS[direction]
        n_row = row + d_row
        n_col = col + d_col
        if state[n_row, n_col, 0]:
            continue  # neighbour already part of the maze
        state[row, col, 1 + direction] = 0
        state[n_row, n_col, 1 + (direction ^ 1)] = 0
        state[n_row, n_col, 0] = 1
        _add_frontier(state, (n_row, n_col), memory)

    # Convert the wall-status matrix into the standard maze format.
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    for row in range(cell_rows):
        for col in range(cell_cols):
            if not state[row, col, 0]:
                continue
            g_row, g_col = cell_to_grid((row, col))
            maze_map[g_row, g_col] = PATH_VALUE
            for direction, (d_row, d_col) in enumerate(_DIRECTIONS):
                if state[row, col, 1 + direction] == 0:
                    maze_map[g_row + d_row, g_col + d_col] = PATH_VALUE

    elapsed = time.perf_counter() - started
    return {
        "maze_matrix": maze_map,
        "start_point": list(cell_to_grid(start_cell)),
        "generation_time": elapsed,
    }
