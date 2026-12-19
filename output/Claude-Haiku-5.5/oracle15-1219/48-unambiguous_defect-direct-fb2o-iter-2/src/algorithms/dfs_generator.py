"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from config import NEIGHBOR_DIRECTIONS, PATH, WALL


def dfs_generate(rows, cols, start, rng):
    """Generate a perfect maze with iterative depth-first search.

    Args:
        rows: odd number of matrix rows.
        cols: odd number of matrix columns.
        start: (row, col) passage cell with odd coordinates.
        rng: numpy random Generator.

    Returns:
        (maze_map, maze_state): maze_map is uint8 with 0 path / 1 wall;
        maze_state is uint8 with 1 for visited passage cells.
    """
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    sr, sc = start
    maze_map[sr, sc] = PATH
    maze_state[sr, sc] = 1
    memory = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in NEIGHBOR_DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 1 <= nr < rows - 1 and 1 <= nc < cols - 1 and maze_state[nr, nc] == 0:
                candidates.append((nr, nc, r + dr, c + dc))
        if not candidates:
            memory.pop()
            continue
        nr, nc, wr, wc = candidates[int(rng.integers(len(candidates)))]
        maze_map[wr, wc] = PATH
        maze_map[nr, nc] = PATH
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    return maze_map, maze_state
