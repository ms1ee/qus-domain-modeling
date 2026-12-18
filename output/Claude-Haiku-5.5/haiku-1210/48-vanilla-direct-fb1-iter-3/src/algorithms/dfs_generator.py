"""Depth-first (recursive backtracker) maze generation.

Two matrices drive the process:
    maze_map   - the maze itself (1 = wall, 0 = path)
    maze_state - visit status of each cell (1 = visited)
A `memory` stack records the DFS states; from the top cell a random
unvisited neighbouring cell is chosen, the wall in between is opened, and
the neighbour is pushed. When no neighbour is left, the state is popped
(backtracking).
"""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from algorithms.common import DIRECTIONS, Cell


def generate_maze(shape: Tuple[int, int], start: Cell, rng: random.Random) -> np.ndarray:
    """Generate an acyclic, connected maze of the given shape.

    Args:
        shape: (rows, cols) of the maze matrix.
        start: starting cell, must be a valid cell position (odd indices).
        rng: random generator used for neighbour selection.

    Returns:
        uint8 numpy array with values 0 and 1.
    """
    h, w = shape
    maze_map = np.ones((h, w), dtype=np.uint8)
    maze_state = np.zeros((h, w), dtype=np.uint8)

    sr, sc = start
    maze_map[sr, sc] = 0
    maze_state[sr, sc] = 1
    memory: List[Cell] = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 1 <= nr <= h - 2 and 1 <= nc <= w - 2 and maze_state[nr, nc] == 0:
                options.append((dr, dc, nr, nc))
        if not options:
            memory.pop()  # backtrack
            continue
        dr, dc, nr, nc = rng.choice(options)
        maze_map[r + dr, c + dc] = 0  # open the wall between the two cells
        maze_map[nr, nc] = 0
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    return maze_map
