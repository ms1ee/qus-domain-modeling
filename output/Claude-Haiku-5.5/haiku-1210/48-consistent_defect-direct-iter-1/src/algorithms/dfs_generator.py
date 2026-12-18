"""Depth-first-search maze generation.

The maze is carved on a lattice of cells that share the parity of the start
point. Starting from the start cell, the algorithm repeatedly moves to a random
unvisited lattice neighbour (two steps away), opening the wall in between, and
backtracks using an explicit memory stack. The result is a perfect maze:
acyclic and fully connected across the lattice.
"""

import numpy as np

from algorithms.common import in_bounds
from config import DIRECTIONS, PATH, WALL


def generate_maze(rows, cols, start_point, rng):
    """Generate a maze of shape (rows, cols) carved from start_point.

    Args:
        rows: number of rows.
        cols: number of columns.
        start_point: validated [row, column] start coordinates.
        rng: random.Random instance used for neighbour selection.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
    """
    sr, sc = start_point
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)   # maze shape
    maze_state = np.zeros((rows, cols), dtype=np.uint8)      # 0 = unvisited, 1 = visited

    maze_map[sr, sc] = PATH
    maze_state[sr, sc] = 1
    memory = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if in_bounds(nr, nc, rows, cols) and maze_state[nr, nc] == 0:
                options.append((nr, nc, r + dr, c + dc))
        if not options:
            memory.pop()  # backtrack
            continue
        nr, nc, mr, mc = rng.choice(options)
        maze_state[nr, nc] = 1
        maze_map[nr, nc] = PATH
        maze_map[mr, mc] = PATH  # open the wall between the two cells
        memory.append((nr, nc))

    return maze_map
