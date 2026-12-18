"""Depth-first (recursive backtracker) maze generation.

Two matrices are maintained for the maze:
    maze_map   - the maze shape (1 = wall, 0 = open path)
    maze_state - visit status for each matrix position
A ``memory`` stack records the DFS state; a random unvisited neighbour
two cells away is chosen at each step, carving the wall in between.
"""

from typing import Optional, Sequence

import numpy as np

_STEP = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(
    rows: int,
    cols: int,
    start_point: Sequence[int],
    rng: Optional[np.random.Generator] = None,
) -> np.ndarray:
    """Generate a perfect maze with DFS.

    Args:
        rows: Matrix rows (must be odd and >= 3).
        cols: Matrix columns (must be odd and >= 3).
        start_point: Matrix coordinate [row, col] of an odd-odd cell.
        rng: Optional numpy random generator.

    Returns:
        uint8 maze matrix with values 0 (path) and 1 (wall).
    """
    if rng is None:
        rng = np.random.default_rng()

    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=bool)

    sr, sc = int(start_point[0]), int(start_point[1])
    maze_map[sr, sc] = 0
    maze_state[sr, sc] = True
    memory = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in _STEP:
            nr, nc = r + dr, c + dc
            if 0 < nr < rows - 1 and 0 < nc < cols - 1 and not maze_state[nr, nc]:
                candidates.append((nr, nc, dr // 2, dc // 2))
        if not candidates:
            memory.pop()
            continue
        nr, nc, hr, hc = candidates[int(rng.integers(len(candidates)))]
        maze_map[r + hr, c + hc] = 0
        maze_map[nr, nc] = 0
        maze_state[nr, nc] = True
        memory.append((nr, nc))

    return maze_map
