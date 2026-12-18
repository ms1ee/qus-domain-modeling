"""Prim's algorithm based maze generation."""

import random

import numpy as np

_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_prim(rows, cols, start=(0, 0), rng=None):
    """Generate a maze of shape (rows, cols) using randomized Prim's algorithm.

    ``memory`` holds the frontier walls as (wall_row, wall_col, cell_row, cell_col).
    Returns (maze_map, maze_state):
      maze_map   - uint8 matrix, 1 = wall, 0 = open
      maze_state - bool matrix of cells already part of the maze
    """
    rng = rng if rng is not None else random.Random()
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=bool)
    memory = []

    def add_frontier(r, c):
        for dr, dc in _STEPS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                memory.append((r + dr, c + dc, nr, nc))

    sr, sc = start
    maze_map[sr, sc] = 0
    maze_state[sr, sc] = True
    add_frontier(sr, sc)

    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        wr, wc, nr, nc = memory.pop()
        if maze_state[nr, nc]:
            continue
        maze_map[wr, wc] = 0
        maze_map[nr, nc] = 0
        maze_state[nr, nc] = True
        add_frontier(nr, nc)

    return maze_map, maze_state
