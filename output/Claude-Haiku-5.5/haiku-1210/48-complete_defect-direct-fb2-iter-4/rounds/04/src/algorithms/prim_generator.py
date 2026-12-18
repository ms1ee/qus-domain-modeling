"""Randomized Prim maze generation.

A flat ``visited`` flag array and a ``memory`` list of opened-wall candidates
(wall cell, target cell) are maintained. A random candidate is removed from the
memory; if its target cell is still unvisited the wall is opened, the target is
marked visited and its new frontier walls are added to the memory.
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


def generate_prim_maze(size, start_point=None, rng=None):
    """Generate a perfect maze using randomized Prim's algorithm.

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
    memory = []  # list of (wall_cell, target_cell)

    def add_frontier(cell):
        for target in lattice_neighbors(cell, shape):
            if not visited[target]:
                wall = ((cell[0] + target[0]) // 2, (cell[1] + target[1]) // 2)
                memory.append((wall, target))

    visited[start] = True
    maze[start] = PASSAGE
    add_frontier(start)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        wall, target = memory.pop()
        if visited[target]:
            continue
        maze[wall] = PASSAGE
        maze[target] = PASSAGE
        visited[target] = True
        add_frontier(target)
    elapsed = time.perf_counter() - began

    end = default_end(start, shape)
    return {
        "maze_matrix": maze,
        "start_point": [start[0], start[1]],
        "end_point": [end[0], end[1]],
        "generation_time": float(elapsed),
    }
