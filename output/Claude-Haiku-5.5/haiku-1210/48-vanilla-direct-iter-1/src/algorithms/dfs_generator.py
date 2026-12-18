"""Depth-first (recursive backtracker) maze generation.

Layout: cells live at even matrix coordinates (2*i, 2*j); odd coordinates are
passages between cells or pillars. A perfect maze (acyclic and connected) is
carved by a DFS that uses an explicit ``memory`` stack.
"""

import numpy as np

from config import DIRECTIONS
from utils.grid import normalize_size, validate_start_in_size


def generate_dfs_maze(size, start_point=(0, 0), rng=None):
    """Generate a perfect maze using randomized DFS.

    Args:
        size: (rows, cols) of the output matrix, or a single int for a square.
        start_point: [row, col] carving start; snapped to the nearest cell
            at or above-left of the given coordinate.
        rng: Optional numpy random Generator.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).

    Raises:
        ValueError: On invalid size or out-of-bounds start.
    """
    rows, cols = normalize_size(size)
    start = validate_start_in_size(start_point, rows, cols)
    if rng is None:
        rng = np.random.default_rng()

    cell_rows, cell_cols = (rows + 1) // 2, (cols + 1) // 2
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)

    sr, sc = start[0] // 2, start[1] // 2
    maze_map[2 * sr, 2 * sc] = 0
    maze_state[sr, sc] = True
    memory = [(sr, sc)]

    while memory:
        ci, cj = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not maze_state[ni, nj]:
                options.append((ni, nj, dr, dc))
        if not options:
            memory.pop()  # backtrack
            continue
        ni, nj, dr, dc = options[int(rng.integers(len(options)))]
        maze_map[2 * ci + dr, 2 * cj + dc] = 0  # open the wall between cells
        maze_map[2 * ni, 2 * nj] = 0
        maze_state[ni, nj] = True
        memory.append((ni, nj))

    return maze_map
