"""Randomised depth-first (recursive backtracker) maze generation."""

import numpy as np

from config import DFS_DTYPE, DIRECTIONS, PATH_VALUE, WALL_VALUE


def snap_to_node(point):
    """Map a cell to the even-indexed node grid that contains it or precedes it."""
    r, c = point
    return (r - r % 2, c - c % 2)


def generate_dfs_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with iterative randomised DFS.

    Cells with even row and column indices are maze nodes; the cells between
    them are passages that are opened when a neighbouring node is carved.

    Args:
        rows: number of matrix rows.
        cols: number of matrix columns.
        start_point: [row, col] where the DFS begins (snapped to the node grid).
        rng: numpy random Generator.

    Returns:
        numpy.ndarray of dtype uint8 with 0 = path and 1 = wall.
    """
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=DFS_DTYPE)
    maze_state = np.zeros((rows, cols), dtype=bool)  # visit status matrix

    root = snap_to_node(start_point)
    maze_map[root] = PATH_VALUE
    maze_state[root] = True
    memory = [root]  # DFS state stack

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                options.append((nr, nc, dr, dc))
        if not options:
            memory.pop()
            continue
        nr, nc, dr, dc = options[int(rng.integers(len(options)))]
        maze_map[r + dr, c + dc] = PATH_VALUE
        maze_map[nr, nc] = PATH_VALUE
        maze_state[nr, nc] = True
        memory.append((nr, nc))

    return maze_map
