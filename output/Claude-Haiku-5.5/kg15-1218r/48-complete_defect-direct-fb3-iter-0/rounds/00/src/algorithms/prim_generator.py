"""Prim-based maze generation."""

import numpy as np

from config import CELL_STEP_DIRECTIONS, PATH, WALL


def generate_prim_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with randomised Prim's algorithm.

    Args:
        rows: odd number of rows.
        cols: odd number of columns.
        start_point: (row, col) even-coordinate cell to start from.
        rng: random.Random-like object providing ``randrange``.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (open) and 1 (wall).
    """
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    # visit flags for every position of the maze.
    visited = np.zeros((rows, cols), dtype=bool)

    sr, sc = start_point
    maze_map[sr, sc] = PATH
    visited[sr, sc] = True

    # memory: list of opened-wall candidates as (wall_r, wall_c, target_r, target_c).
    memory = []

    def add_frontier(r, c):
        for dr, dc in CELL_STEP_DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                memory.append((r + dr // 2, c + dc // 2, nr, nc))

    add_frontier(sr, sc)
    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        wr, wc, nr, nc = memory.pop()
        if visited[nr, nc]:
            continue
        maze_map[wr, wc] = PATH
        maze_map[nr, nc] = PATH
        visited[nr, nc] = True
        add_frontier(nr, nc)
    return maze_map
