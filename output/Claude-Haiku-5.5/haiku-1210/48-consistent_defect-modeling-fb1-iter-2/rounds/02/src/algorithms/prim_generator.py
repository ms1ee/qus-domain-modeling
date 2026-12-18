"""Prim's algorithm based maze generation.

Each logical cell is represented by a depth-5 vector ``[visited, wall_top,
wall_bottom, wall_left, wall_right]`` (True means the flag is set / the wall
exists). Starting from the given cell, a random frontier wall is selected; if
the cell behind it is unvisited the wall is opened and the new cell's walls
join the frontier. Opened walls are recorded in ``memory``. Finally the wall
status matrix is converted into the standard maze matrix (shape
``(2*size+1, 2*size+1)``, dtype int32, 0 = path, 1 = wall).
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Tuple

import numpy as np

from algorithms.common import DIRECTIONS
from config import PATH, WALL

# Index of the opposite wall for each direction in DIRECTIONS.
OPPOSITE: Tuple[int, int, int, int] = (1, 0, 3, 2)


def generate_prim_maze(
    size: int, start_cell: Tuple[int, int], rng: random.Random
) -> Dict[str, Any]:
    """Generate a perfect maze using randomized Prim's algorithm.

    Args:
        size: number of logical cells per side (>= 1).
        start_cell: starting cell ``(row, column)`` in cell coordinates.
        rng: random number generator used for frontier selection.

    Returns:
        dict with ``maze_matrix`` (int32), ``generation_time`` (seconds),
        ``memory`` (list of opened walls as cell pairs).
    """
    started = time.perf_counter()
    n = size
    start_row, start_col = start_cell

    # Depth-5 vector per cell: [visited, top, bottom, left, right].
    cell_info = np.zeros((n, n, 5), dtype=bool)
    cell_info[:, :, 1:] = True  # all walls initially present
    cell_info[start_row, start_col, 0] = True

    frontier: List[Tuple[int, int, int]] = []  # (row, col, direction)
    memory: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []

    for d_idx, (d_row, d_col) in enumerate(DIRECTIONS):
        n_row, n_col = start_row + d_row, start_col + d_col
        if 0 <= n_row < n and 0 <= n_col < n:
            frontier.append((start_row, start_col, d_idx))

    while frontier:
        pick = rng.randrange(len(frontier))
        frontier[pick], frontier[-1] = frontier[-1], frontier[pick]
        row, col, d_idx = frontier.pop()
        d_row, d_col = DIRECTIONS[d_idx]
        n_row, n_col = row + d_row, col + d_col
        if cell_info[n_row, n_col, 0]:
            continue  # neighbour already in the maze

        # Open the wall between the two cells.
        cell_info[row, col, 1 + d_idx] = False
        cell_info[n_row, n_col, 1 + OPPOSITE[d_idx]] = False
        cell_info[n_row, n_col, 0] = True
        memory.append(((row, col), (n_row, n_col)))

        for nd_idx, (e_row, e_col) in enumerate(DIRECTIONS):
            x_row, x_col = n_row + e_row, n_col + e_col
            if 0 <= x_row < n and 0 <= x_col < n and not cell_info[x_row, x_col, 0]:
                frontier.append((n_row, n_col, nd_idx))

    # Convert the wall status matrix into the standard maze format.
    maze = np.full((2 * n + 1, 2 * n + 1), WALL, dtype=np.int32)
    for row in range(n):
        for col in range(n):
            maze[2 * row + 1, 2 * col + 1] = PATH
            for d_idx, (d_row, d_col) in enumerate(DIRECTIONS):
                if not cell_info[row, col, 1 + d_idx]:
                    maze[2 * row + 1 + d_row, 2 * col + 1 + d_col] = PATH

    elapsed = time.perf_counter() - started
    return {
        "maze_matrix": maze,
        "generation_time": elapsed,
        "memory": memory,
    }
