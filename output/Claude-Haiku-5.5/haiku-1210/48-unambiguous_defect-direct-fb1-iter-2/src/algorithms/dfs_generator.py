"""Depth-first (recursive backtracker) maze generation.

Cells lie at even (row, col) indices; odd indices hold the walls between cells.
"""

import numpy as np

from algorithms.common import PATH, WALL

_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows, cols: odd dimensions >= 3.
        start_point: (row, col) cell start (even indices).
        rng: numpy random Generator.

    Returns:
        (maze_map, maze_state): maze_map is the uint8 wall/path matrix,
        maze_state is the uint8 visit-status matrix over the grid.
    """
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    sr, sc = start_point
    maze_map[sr, sc] = PATH
    maze_state[sr, sc] = 1
    memory = [(sr, sc)]  # DFS stack of visited cells

    while memory:
        cr, cc = memory[-1]
        candidates = []
        for dr, dc in _STEPS:
            nr, nc = cr + dr, cc + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                candidates.append((nr, nc))
        if candidates:
            nr, nc = candidates[int(rng.integers(len(candidates)))]
            maze_map[(cr + nr) // 2, (cc + nc) // 2] = PATH  # knock down wall
            maze_map[nr, nc] = PATH
            maze_state[nr, nc] = 1
            memory.append((nr, nc))
        else:
            memory.pop()

    return maze_map, maze_state
