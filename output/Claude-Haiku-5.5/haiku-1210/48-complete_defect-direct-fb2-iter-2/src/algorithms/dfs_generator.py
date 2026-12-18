"""Depth-first (recursive backtracker) maze generation.

The maze is built on a lattice of cells located at even row/column indices.
A ``memory`` stack records the DFS states; from the current cell a random
unvisited neighbour (two steps away) is chosen, the wall between them is
opened, and the search backtracks (pops memory) when no neighbour is left.
"""

import time

import numpy as np

from algorithms.common import farthest_open_cell, normalize_size, prepare_start
from config import OPEN_VALUE, WALL_VALUE

_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(size, start_point=None, rng=None):
    """Generate a perfect maze with depth-first search.

    Args:
        size: int or ``(rows, cols)`` maze dimensions.
        start_point: ``[row, col]`` starting cell (default ``[0, 0]``).
        rng: optional ``numpy.random.Generator``.

    Returns:
        dict with ``maze_matrix`` (uint8 ndarray of 0/1), ``start_point``,
        ``end_point`` and ``generation_time`` (seconds).

    Raises:
        ValueError: for invalid sizes or out-of-bounds start points.
    """
    rows, cols = normalize_size(size)
    start = prepare_start((rows, cols), start_point)
    if rng is None:
        rng = np.random.default_rng()

    began = time.perf_counter()
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    state = np.zeros((rows, cols), dtype=np.uint8)  # visit status matrix

    memory = [start]
    state[start] = 1
    maze[start] = OPEN_VALUE

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in _STEPS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and state[nr, nc] == 0:
                candidates.append((nr, nc, r + dr // 2, c + dc // 2))
        if candidates:
            nr, nc, wr, wc = candidates[int(rng.integers(len(candidates)))]
            maze[wr, wc] = OPEN_VALUE
            maze[nr, nc] = OPEN_VALUE
            state[nr, nc] = 1
            memory.append((nr, nc))
        else:
            memory.pop()  # backtrack

    generation_time = time.perf_counter() - began
    end = farthest_open_cell(maze, start)
    return {
        "maze_matrix": maze,
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": generation_time,
    }
