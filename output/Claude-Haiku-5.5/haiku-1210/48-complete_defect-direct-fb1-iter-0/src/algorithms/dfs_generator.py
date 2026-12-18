"""Maze generation using randomized depth-first search (recursive backtracker)."""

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
    """Generate a maze with iterative DFS.

    Cells sit on the lattice sharing the start point's row/column parity; each
    carving step removes the wall between the current cell and a random unvisited
    neighbour. `memory` is the DFS stack of visited cells.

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
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.full((rows, cols), UNVISITED, dtype=np.uint8)

    sr, sc = start
    maze_map[sr, sc] = PASSAGE
    maze_state[sr, sc] = VISITED
    memory = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == UNVISITED:
                candidates.append((nr, nc, dr, dc))
        if not candidates:
            memory.pop()
            continue
        nr, nc, dr, dc = rng.choice(candidates)
        maze_map[r + dr, c + dc] = PASSAGE
        maze_map[nr, nc] = PASSAGE
        maze_state[nr, nc] = VISITED
        memory.append((nr, nc))

    elapsed = time.perf_counter() - began
    end = lattice_end_point((rows, cols), start)
    return {
        "maze_matrix": maze_map,
        "start_point": list(start),
        "end_point": end,
        "generation_time": elapsed,
        "algorithm": "dfs",
    }
