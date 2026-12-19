"""Prim's algorithm maze generation."""

import random

import numpy as np

from algorithms.common import Cell, cell_grid_shape
from config import DIRECTIONS, PATH, WALL


def generate_maze(rows: int, cols: int, start: Cell, rng: random.Random) -> np.ndarray:
    """Generate a maze of shape (rows, cols) using randomized Prim's algorithm.

    Args:
        rows: Maze row count.
        cols: Maze column count.
        start: Starting coordinate (must be within bounds).
        rng: Random source used to choose frontier walls.

    Returns:
        uint8 maze matrix with values 0 (path) and 1 (wall).
    """
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    visited = np.zeros((cell_rows, cell_cols), dtype=bool)  # visit flags

    sr, sc = start[0] // 2, start[1] // 2
    maze_map[2 * sr, 2 * sc] = PATH
    visited[sr, sc] = True

    walls = []     # wall vector: candidate walls as ((from_cell), (to_cell))
    opened = []    # memory of opened walls

    def add_frontier(i: int, j: int) -> None:
        for di, dj in DIRECTIONS:
            ni, nj = i + di, j + dj
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not visited[ni, nj]:
                walls.append(((i, j), (ni, nj)))

    add_frontier(sr, sc)
    while walls:
        k = rng.randrange(len(walls))
        walls[k], walls[-1] = walls[-1], walls[k]
        (i, j), (ni, nj) = walls.pop()
        if visited[ni, nj]:
            continue
        visited[ni, nj] = True
        maze_map[i + ni, j + nj] = PATH  # open the wall
        maze_map[2 * ni, 2 * nj] = PATH
        opened.append(((i, j), (ni, nj)))
        add_frontier(ni, nj)

    return maze_map
