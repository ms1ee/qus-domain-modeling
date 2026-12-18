"""Depth-first (recursive backtracker) maze generation.

Cells live at even matrix coordinates; odd coordinates between cells are
walls that get carved when a passage is opened. Expansion starts from the
given start point (default [0, 0]).
"""

import numpy as np

from config import PATH_VALUE, WALL_VALUE


def generate_dfs_maze(rows, cols, start, rng):
    """Generate a perfect maze with DFS.

    Args:
        rows: number of matrix rows.
        cols: number of matrix columns.
        start: (row, col) cell start with both coordinates even.
        rng: random.Random-like object providing ``choice``.

    Returns:
        numpy.ndarray of dtype uint8 with 0 = path and 1 = wall.
    """
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)   # maze shape
    maze_state = np.zeros((rows, cols), dtype=np.uint8)            # 0 unvisited, 1 visited

    sr, sc = start
    maze_map[sr, sc] = PATH_VALUE
    maze_state[sr, sc] = 1
    memory = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                candidates.append((nr, nc, r + dr, c + dc))
        if candidates:
            nr, nc, wr, wc = rng.choice(candidates)
            maze_map[wr, wc] = PATH_VALUE
            maze_map[nr, nc] = PATH_VALUE
            maze_state[nr, nc] = 1
            memory.append((nr, nc))
        else:
            memory.pop()

    return maze_map
