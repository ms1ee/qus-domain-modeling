"""Depth-first (recursive backtracker) maze generation."""

import numpy as np


def generate(rows, cols, start_point, rng):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows: Number of rows of the maze matrix.
        cols: Number of columns of the maze matrix.
        start_point: [row, col] cell position (both indices must be even).
        rng: numpy random Generator.

    Returns:
        numpy.ndarray (uint8) of shape (rows, cols); 1 = wall, 0 = path.
    """
    directions = ((-1, 0), (0, 1), (1, 0), (0, -1))
    # maze_map: wall/path matrix; maze_state: visit status matrix
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    sr, sc = int(start_point[0]), int(start_point[1])
    maze_map[sr, sc] = 0
    maze_state[sr, sc] = 1
    memory = [(sr, sc)]  # DFS stack of visited cells

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in directions:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                candidates.append((dr, dc, nr, nc))
        if not candidates:
            memory.pop()
            continue
        dr, dc, nr, nc = candidates[int(rng.integers(len(candidates)))]
        maze_map[r + dr, c + dc] = 0  # carve passage between cells
        maze_map[nr, nc] = 0
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    return maze_map
