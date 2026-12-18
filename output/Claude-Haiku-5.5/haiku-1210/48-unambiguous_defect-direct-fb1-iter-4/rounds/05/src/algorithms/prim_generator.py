"""Prim-style maze generator.

The state tensor has depth 5 per logical cell:
  channel 0      - visited flag
  channels 1..4  - wall status towards up, down, left, right
The memory list holds frontier walls (cell_row, cell_col, direction) that
are randomly selected for expansion.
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

STATE_DEPTH = 5


def _visit_cell(state, cell, memory):
    """Mark a cell visited and add its in-bounds frontier walls to memory."""
    cell_r, cell_c = cell
    state[cell_r, cell_c, 0] = True
    rows, cols = state.shape[0], state.shape[1]
    for direction, (d_row, d_col) in enumerate(DIRECTIONS):
        if 0 <= cell_r + d_row < rows and 0 <= cell_c + d_col < cols:
            memory.append((cell_r, cell_c, direction))


def generate_maze(size, start_point=DEFAULT_START_POINT, rng=None):
    """Generate a perfect maze of shape (rows, columns) using Prim's algorithm.

    Returns a numpy.ndarray (uint8, 0 = path, 1 = wall) built from the wall
    status matrix. The start point is always open and connected.
    """
    height, width = resolve_size(size)
    start = to_point(start_point, "start_point")
    check_start_in_bounds(start, height, width)
    if rng is None:
        rng = np.random.default_rng()

    cell_rows, cell_cols = cell_dims(height, width)
    state = np.zeros((cell_rows, cell_cols, STATE_DEPTH), dtype=bool)
    state[:, :, 1:] = True  # every wall starts intact

    memory = []
    start_cell = (min(start[0] // 2, cell_rows - 1), min(start[1] // 2, cell_cols - 1))
    _visit_cell(state, start_cell, memory)

    while memory:
        index = int(rng.integers(len(memory)))
        memory[index], memory[-1] = memory[-1], memory[index]
        cell_r, cell_c, direction = memory.pop()
        d_row, d_col = DIRECTIONS[direction]
        n_r, n_c = cell_r + d_row, cell_c + d_col
        if state[n_r, n_c, 0]:
            continue
        state[cell_r, cell_c, 1 + direction] = False
        state[n_r, n_c, 1 + (direction ^ 1)] = False
        _visit_cell(state, (n_r, n_c), memory)

    maze = make_wall_grid(height, width)
    for cell_r in range(cell_rows):
        for cell_c in range(cell_cols):
            maze[2 * cell_r, 2 * cell_c] = PATH
            for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                if not state[cell_r, cell_c, 1 + direction]:
                    maze[2 * cell_r + d_row, 2 * cell_c + d_col] = PATH

    open_point(maze, start)
    return maze
