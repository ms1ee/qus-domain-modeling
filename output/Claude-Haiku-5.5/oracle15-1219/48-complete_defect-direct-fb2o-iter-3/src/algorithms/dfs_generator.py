"""Depth-first search (recursive backtracker) maze generation."""

import random

import numpy as np

from algorithms.common import Cell, cell_grid_shape
from config import DIRECTIONS, PATH, WALL


def generate_maze(rows: int, cols: int, start: Cell, rng: random.Random) -> np.ndarray:
    """Generate a maze of shape (rows, cols) using DFS.

    Cells live at even coordinates; walls between cells are odd coordinates.
    The start point is snapped down to the nearest cell coordinate.

    Args:
        rows: Maze row count.
        cols: Maze column count.
        start: Starting coordinate (must be within bounds).
        rng: Random source used to pick unvisited neighbours.

    Returns:
        uint8 maze matrix with values 0 (path) and 1 (wall).
    """
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)  # visit status

    sr, sc = start[0] // 2, start[1] // 2
    maze_map[2 * sr, 2 * sc] = PATH
    maze_state[sr, sc] = True
    memory = [(sr, sc)]  # DFS stack

    while memory:
        ci, cj = memory[-1]
        candidates = []
        for di, dj in DIRECTIONS:
            ni, nj = ci + di, cj + dj
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not maze_state[ni, nj]:
                candidates.append((ni, nj))
        if not candidates:
            memory.pop()  # backtrack
            continue
        ni, nj = rng.choice(candidates)
        maze_state[ni, nj] = True
        maze_map[ci + ni, cj + nj] = PATH  # open the wall between the two cells
        maze_map[2 * ni, 2 * nj] = PATH
        memory.append((ni, nj))

    return maze_map
