"""Prim's algorithm maze generation.

Each cell of the cell grid is described by a vector of depth 5:
index 0 = visited flag, indices 1..4 = wall status up, down, left, right
(True = wall closed, False = wall open). Frontier walls are kept in the
`memory` list; a random frontier wall is opened whenever it leads to an
unvisited cell. The wall status array is finally converted into the standard
maze matrix (0 = path, 1 = wall).
"""

import random
import time

import numpy as np

from config import MAZE_PATH_VALUE, MAZE_WALL_VALUE, PRIM_DEFAULT_START
from .common import farthest_cell, normalize_size, resolve_cell_start

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # up, down, left, right
_OPPOSITE = (1, 0, 3, 2)


def generate_prim_maze(size, start_point=None, seed=None):
    """Generate a maze with Prim's algorithm.

    Args:
        size: int or (rows, cols) matrix dimensions of the maze.
        start_point: [row, col] starting coordinate (default [1, 1]).
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_matrix (int32, 0 = path, 1 = wall), start_point,
        end_point and generation_time (seconds).
    """
    rows, cols = normalize_size(size)
    if start_point is None:
        start_point = PRIM_DEFAULT_START
    cell_rows, cell_cols = (rows - 1) // 2, (cols - 1) // 2
    ci0, cj0 = resolve_cell_start(start_point, rows, cols)

    rng = random.Random(seed)
    t0 = time.perf_counter()

    # cells[i, j] = [visited, wall_up, wall_down, wall_left, wall_right]
    cells = np.zeros((cell_rows, cell_cols, 5), dtype=bool)
    cells[:, :, 1:] = True

    memory = []  # frontier walls as (cell_i, cell_j, direction)

    def add_walls(i, j):
        for d, (dr, dc) in enumerate(_DIRECTIONS):
            ni, nj = i + dr, j + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols:
                memory.append((i, j, d))

    cells[ci0, cj0, 0] = True
    add_walls(ci0, cj0)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        i, j, d = memory.pop()
        dr, dc = _DIRECTIONS[d]
        ni, nj = i + dr, j + dc
        if cells[ni, nj, 0]:
            continue  # the wall leads to an already visited cell
        cells[i, j, 1 + d] = False
        cells[ni, nj, 1 + _OPPOSITE[d]] = False
        cells[ni, nj, 0] = True
        add_walls(ni, nj)

    maze = np.full((rows, cols), MAZE_WALL_VALUE, dtype=np.int32)
    for i in range(cell_rows):
        for j in range(cell_cols):
            maze[2 * i + 1, 2 * j + 1] = MAZE_PATH_VALUE
            if j + 1 < cell_cols and not cells[i, j, 4]:
                maze[2 * i + 1, 2 * j + 2] = MAZE_PATH_VALUE
            if i + 1 < cell_rows and not cells[i, j, 2]:
                maze[2 * i + 2, 2 * j + 1] = MAZE_PATH_VALUE

    elapsed = time.perf_counter() - t0
    start = [2 * ci0 + 1, 2 * cj0 + 1]
    end = farthest_cell(maze, (start[0], start[1]))
    return {
        "maze_matrix": maze,
        "start_point": start,
        "end_point": end,
        "generation_time": elapsed,
    }
