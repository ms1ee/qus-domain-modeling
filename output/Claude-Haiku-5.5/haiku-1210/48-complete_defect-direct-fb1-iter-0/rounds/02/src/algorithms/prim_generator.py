"""Maze generation using randomized Prim's algorithm."""

import random
import time

import numpy as np

from config import DIRECTIONS, PASSAGE, UNVISITED, VISITED, WALL
from maze_utils import (
    check_generation_start,
    lattice_end_point,
    normalize_size,
)


def generate(size, start_point=None, rng=None):
    """Generate a maze with Prim's algorithm.

    A flat vector covers the whole maze with visit flags and wall statuses. `memory`
    holds candidate walls (wall cell, target cell) between visited and unvisited
    lattice cells; a random candidate is opened each step.

    Args:
        size: int or (rows, cols).
        start_point: Starting [row, col]; defaults to [0, 0].
        rng: Optional random.Random instance.

    Returns:
        dict: maze_matrix (uint8 0/1), start_point, end_point, generation_time, algorithm.
    """
    rng = rng if rng is not None else random.Random()
    rows, cols = normalize_size(size)
    start = check_generation_start((rows, cols), start_point)

    began = time.perf_counter()
    total = rows * cols
    visit_flags = np.full(total, UNVISITED, dtype=np.uint8)
    wall_status = np.full(total, WALL, dtype=np.uint8)
    memory = []

    def idx(r, c):
        return r * cols + c

    def add_walls(r, c):
        for dr, dc in DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and visit_flags[idx(nr, nc)] == UNVISITED:
                memory.append((r + dr, c + dc, nr, nc))

    sr, sc = start
    visit_flags[idx(sr, sc)] = VISITED
    wall_status[idx(sr, sc)] = PASSAGE
    add_walls(sr, sc)

    while memory:
        pos = rng.randrange(len(memory))
        memory[pos], memory[-1] = memory[-1], memory[pos]
        wr, wc, tr, tc = memory.pop()
        target = idx(tr, tc)
        if visit_flags[target] == VISITED:
            continue
        wall_status[idx(wr, wc)] = PASSAGE
        wall_status[target] = PASSAGE
        visit_flags[target] = VISITED
        add_walls(tr, tc)

    maze_map = wall_status.reshape(rows, cols).copy()
    elapsed = time.perf_counter() - began
    end = lattice_end_point((rows, cols), start)
    return {
        "maze_matrix": maze_map,
        "start_point": list(start),
        "end_point": end,
        "generation_time": elapsed,
        "algorithm": "prim",
    }
