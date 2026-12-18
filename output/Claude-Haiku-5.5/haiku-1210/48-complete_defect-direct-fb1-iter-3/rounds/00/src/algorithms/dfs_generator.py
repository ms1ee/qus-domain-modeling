"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from algorithms.common import CELL_OFFSETS, PATH, WALL


def generate_dfs_maze(shape, start, rng):
    """Carve a perfect maze with an iterative depth-first search.

    Args:
        shape: (rows, cols) of the maze matrix.
        start: (row, col) cell coordinates; both values must be even.
        rng: numpy random Generator used to choose unvisited neighbours.

    Returns:
        Tuple (maze_map, maze_state): maze_map is a uint8 matrix of 0/1 and
        maze_state holds visit flags for the cell grid.
    """
    rows, cols = shape
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    sr, sc = start
    maze_map[sr, sc] = PATH
    maze_state[sr, sc] = 1
    memory = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in CELL_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                candidates.append((nr, nc, r + (dr // 2), c + (dc // 2)))
        if not candidates:
            memory.pop()
            continue
        nr, nc, wr, wc = candidates[int(rng.integers(len(candidates)))]
        maze_map[wr, wc] = PATH
        maze_map[nr, nc] = PATH
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    return maze_map, maze_state
