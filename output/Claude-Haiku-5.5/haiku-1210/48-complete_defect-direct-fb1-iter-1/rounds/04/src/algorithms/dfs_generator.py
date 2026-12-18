"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs(rows, cols, start=(0, 0), rng=None):
    """Generate a maze of shape (rows, cols) using randomized DFS.

    Cells live at even (row, col) coordinates; odd coordinates are walls
    unless carved. Returns (maze_map, maze_state):
      maze_map   - uint8 matrix, 1 = wall, 0 = open
      maze_state - bool matrix of visited cells
    """
    rng = rng if rng is not None else random.Random()
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=bool)

    sr, sc = start
    maze_map[sr, sc] = 0
    maze_state[sr, sc] = True
    memory = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in _STEPS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                candidates.append((dr, dc))
        if candidates:
            dr, dc = rng.choice(candidates)
            nr, nc = r + 2 * dr, c + 2 * dc
            maze_map[r + dr, c + dc] = 0
            maze_map[nr, nc] = 0
            maze_state[nr, nc] = True
            memory.append((nr, nc))
        else:
            memory.pop()

    return maze_map, maze_state
