"""Prim's algorithm maze generation.

Output convention: 1 = path, 0 = wall.
"""

import random
import time

import numpy as np

from algorithms.common import (
    CELL_STEPS,
    OPEN_VALUE,
    WALL_VALUE,
    check_in_bounds,
    farthest_open_cell,
    normalize_point,
    normalize_size,
    to_coordinate_list,
)

# Layout of the per-cell wall status vector (depth 3).
_VISITED = 0
_EAST_OPEN = 1
_SOUTH_OPEN = 2


def _open_wall(wall_info, cell_a, cell_b):
    """Record that the wall between two neighbouring cells has been opened."""
    row = min(cell_a[0], cell_b[0])
    col = min(cell_a[1], cell_b[1])
    if cell_a[0] == cell_b[0]:
        wall_info[row, col, _EAST_OPEN] = 1
    else:
        wall_info[row, col, _SOUTH_OPEN] = 1


def prim_generate(size, start_point=(1, 1), seed=None):
    """Generate a perfect maze with Prim's algorithm grown from start_point.

    A wall-status array of depth 3 per cell stores [visited, east opened,
    south opened]. Frontier edges are kept in a memory list and chosen at random.
    The wall-status matrix is then converted into a standard maze matrix
    (int32, 1 = path, 0 = wall).

    Returns a dict with: maze_matrix (int32), start_point, end_point,
    generation_time (seconds).
    """
    rows, cols = normalize_size(size)
    start = normalize_point(start_point, "start_point")
    check_in_bounds(start, (rows, cols), "start_point")

    rng = random.Random(seed)
    began = time.perf_counter()

    wall_info = np.zeros((rows, cols, 3), dtype=np.uint8)
    wall_info[start[0], start[1], _VISITED] = 1
    memory = []  # frontier edges: (visited cell, unvisited cell)

    def add_frontier(cell):
        for d_row, d_col in CELL_STEPS:
            n_row, n_col = cell[0] + d_row, cell[1] + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and wall_info[n_row, n_col, _VISITED] == 0:
                memory.append((cell, (n_row, n_col)))

    add_frontier(start)
    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        cell_a, cell_b = memory.pop()
        if wall_info[cell_b[0], cell_b[1], _VISITED]:
            continue
        _open_wall(wall_info, cell_a, cell_b)
        wall_info[cell_b[0], cell_b[1], _VISITED] = 1
        add_frontier(cell_b)

    # Convert the wall status matrix into a standard maze matrix.
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    maze[wall_info[:, :, _VISITED] == 1] = OPEN_VALUE
    east_rows, east_cols = np.nonzero(wall_info[:, :, _EAST_OPEN])
    maze[east_rows, east_cols + 1] = OPEN_VALUE
    south_rows, south_cols = np.nonzero(wall_info[:, :, _SOUTH_OPEN])
    maze[south_rows + 1, south_cols] = OPEN_VALUE

    end = farthest_open_cell(maze, start)
    elapsed = time.perf_counter() - began

    return {
        "maze_matrix": maze,
        "start_point": to_coordinate_list([start])[0],
        "end_point": to_coordinate_list([end])[0],
        "generation_time": elapsed,
    }
