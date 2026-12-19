"""Depth-first (recursive backtracker) maze generation.

Works on an odd-sized grid where cells lie at odd row/column indices and
walls lie between them.
"""

import numpy as np

from config import DIRECTIONS, PATH, WALL


def generate_dfs_maze(height, width, start, rng):
    """Generate a perfect maze with DFS.

    Args:
        height, width: odd integers >= 3.
        start: (row, col) odd-indexed cell to start carving from.
        rng: object with randrange(n) (e.g. random.Random).

    Returns:
        (maze_map, maze_state):
            maze_map: uint8 matrix, 1 = wall, 0 = open.
            maze_state: uint8 matrix, 1 where a cell was visited.
    """
    if height < 3 or width < 3 or height % 2 == 0 or width % 2 == 0:
        raise ValueError("DFS generator requires odd dimensions of at least 3")

    maze_map = np.full((height, width), WALL, dtype=np.uint8)
    maze_state = np.zeros((height, width), dtype=np.uint8)

    sr, sc = start
    maze_map[sr, sc] = PATH
    maze_state[sr, sc] = 1
    memory = [(sr, sc)]  # DFS stack of cells

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 1 <= nr < height - 1 and 1 <= nc < width - 1 and maze_state[nr, nc] == 0:
                options.append((nr, nc, dr, dc))
        if not options:
            memory.pop()
            continue
        nr, nc, dr, dc = options[rng.randrange(len(options))]
        maze_map[r + dr, c + dc] = PATH
        maze_map[nr, nc] = PATH
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    return maze_map, maze_state
