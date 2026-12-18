"""Depth-first (recursive backtracker) maze generation algorithm.

The maze is built on a lattice of nodes sharing the row/column parity of the
starting point. Starting from the start node, the algorithm repeatedly moves to
a random unvisited lattice neighbour, carving the passage between them, and
backtracks using the `memory` stack when no unvisited neighbours remain. The
result is a spanning tree of the lattice: acyclic and connected.

Convention: 1 = wall, 0 = path.
"""

import random
from typing import Optional, Tuple

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE


def generate_dfs_maze(
    rows: int,
    cols: int,
    start: Tuple[int, int],
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Generate a maze with depth-first search.

    Args:
        rows: Number of rows of the maze.
        cols: Number of columns of the maze.
        start: Starting [row, column] node (already validated to be in bounds).
        rng: Optional random generator for reproducibility.

    Returns:
        (maze_map, maze_state):
            maze_map: uint8 matrix of shape (rows, cols) with 0 (path) / 1 (wall).
            maze_state: bool matrix of shape (rows, cols) marking visited lattice nodes.
    """
    if rng is None:
        rng = random.Random()

    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=bool)

    s_row, s_col = start
    maze_map[s_row, s_col] = PATH_VALUE
    maze_state[s_row, s_col] = True

    memory = [(s_row, s_col)]
    while memory:
        row, col = memory[-1]
        unvisited = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not maze_state[n_row, n_col]:
                unvisited.append((d_row, d_col))
        if not unvisited:
            memory.pop()
            continue
        d_row, d_col = rng.choice(unvisited)
        n_row, n_col = row + 2 * d_row, col + 2 * d_col
        # Carve the wall between the current node and the chosen neighbour.
        maze_map[row + d_row, col + d_col] = PATH_VALUE
        maze_map[n_row, n_col] = PATH_VALUE
        maze_state[n_row, n_col] = True
        memory.append((n_row, n_col))

    return maze_map, maze_state
