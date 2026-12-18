"""Prim-style maze generation.

A ``visited`` flag matrix tracks the carved cells. The ``memory`` list stores
the walls on the frontier (wall position plus the unvisited cell behind it).
A random frontier wall is selected each step; if its target cell is still
unvisited the wall is opened, guaranteeing connectivity.
"""

import time

import numpy as np

from algorithms.common import farthest_open_cell, normalize_size, prepare_start
from config import OPEN_VALUE, WALL_VALUE

_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_prim_maze(size, start_point=None, rng=None):
    """Generate a perfect maze with Prim's algorithm.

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
    visited = np.zeros((rows, cols), dtype=bool)  # visit flags
    memory = []  # opened-wall candidates: (wall_r, wall_c, cell_r, cell_c)

    def add_frontier(r, c):
        for dr, dc in _STEPS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                memory.append((r + dr // 2, c + dc // 2, nr, nc))

    visited[start] = True
    maze[start] = OPEN_VALUE
    add_frontier(start[0], start[1])

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        wr, wc, nr, nc = memory.pop()
        if not visited[nr, nc]:
            maze[wr, wc] = OPEN_VALUE
            maze[nr, nc] = OPEN_VALUE
            visited[nr, nc] = True
            add_frontier(nr, nc)

    generation_time = time.perf_counter() - began
    end = farthest_open_cell(maze, start)
    return {
        "maze_matrix": maze,
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": generation_time,
    }
