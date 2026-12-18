"""Randomized depth-first (recursive backtracker) maze generation.

The maze is built on a lattice of cells whose coordinates share the parity of
the start point. A ``memory`` stack records the DFS states: from the current
cell an unvisited lattice neighbour is chosen at random and the wall between
them is opened; when no neighbour is unvisited the state is popped.
"""

import random
import time

import numpy as np

from algorithms.common import (
    default_end,
    lattice_neighbors,
    normalize_size,
    resolve_generation_start,
)
from config import PASSAGE, WALL


def generate_dfs_maze(size, start_point=None, rng=None):
    """Generate a perfect maze using DFS.

    Args:
        size: int or (rows, cols).
        start_point: [row, col] starting coordinate, default [0, 0].
        rng: optional random.Random instance for reproducibility.

    Returns:
        dict with keys maze_matrix (uint8 ndarray of 0/1), start_point,
        end_point (both [row, col]) and generation_time (seconds).

    Raises:
        TypeError / ValueError for invalid size or start coordinates.
    """
    rows, cols = normalize_size(size)
    shape = (rows, cols)
    start = resolve_generation_start(start_point, shape)
    if rng is None:
        rng = random.Random()

    maze = np.full(shape, WALL, dtype=np.uint8)
    visited = np.zeros(shape, dtype=bool)

    began = time.perf_counter()
    memory = [start]
    visited[start] = True
    maze[start] = PASSAGE

    while memory:
        current = memory[-1]
        unvisited = [n for n in lattice_neighbors(current, shape) if not visited[n]]
        if not unvisited:
            memory.pop()
            continue
        nxt = rng.choice(unvisited)
        wall = ((current[0] + nxt[0]) // 2, (current[1] + nxt[1]) // 2)
        maze[wall] = PASSAGE
        maze[nxt] = PASSAGE
        visited[nxt] = True
        memory.append(nxt)
    elapsed = time.perf_counter() - began

    end = default_end(start, shape)
    return {
        "maze_matrix": maze,
        "start_point": [start[0], start[1]],
        "end_point": [end[0], end[1]],
        "generation_time": float(elapsed),
    }
