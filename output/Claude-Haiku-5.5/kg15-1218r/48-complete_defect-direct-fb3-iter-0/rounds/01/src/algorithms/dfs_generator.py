"""Randomised depth-first maze generation (recursive backtracker)."""

import numpy as np

from config import CELL_STEP_DIRECTIONS, PATH, WALL


def generate_dfs_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with DFS.

    Args:
        rows: odd number of rows.
        cols: odd number of columns.
        start_point: (row, col) even-coordinate cell to start carving from.
        rng: random.Random-like object providing ``choice``.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (open) and 1 (wall).
    """
    # maze_map: wall/open layout; maze_state: visit status of each position.
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    sr, sc = start_point
    maze_map[sr, sc] = PATH
    maze_state[sr, sc] = 1

    # memory: DFS stack of visited cells used for backtracking.
    memory = [(sr, sc)]
    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in CELL_STEP_DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                candidates.append((nr, nc, dr, dc))
        if not candidates:
            memory.pop()
            continue
        nr, nc, dr, dc = rng.choice(candidates)
        # Open the wall between the current cell and the chosen neighbour.
        maze_map[r + dr // 2, c + dc // 2] = PATH
        maze_map[nr, nc] = PATH
        maze_state[nr, nc] = 1
        memory.append((nr, nc))
    return maze_map
