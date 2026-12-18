"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from config import DIRECTIONS, PATH, WALL


def generate_dfs_maze(rows, cols, start_cell=(0, 0), rng=None):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows: number of cell rows.
        cols: number of cell columns.
        start_cell: (row, col) cell index where carving starts.
        rng: optional random.Random instance.

    Returns:
        uint8 numpy array of shape (2*rows+1, 2*cols+1) with values 0/1.
        Cell (r, c) lives at matrix position (2r+1, 2c+1).
    """
    rng = rng or random.Random()
    maze = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
    visited = np.zeros((rows, cols), dtype=bool)

    sr, sc = start_cell
    visited[sr, sc] = True
    maze[2 * sr + 1, 2 * sc + 1] = PATH

    # memory: DFS state stack of cells currently being expanded.
    memory = [(sr, sc)]
    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                candidates.append((nr, nc, dr, dc))
        if not candidates:
            memory.pop()  # backtrack
            continue
        nr, nc, dr, dc = rng.choice(candidates)
        visited[nr, nc] = True
        maze[2 * r + 1 + dr, 2 * c + 1 + dc] = PATH  # carve the wall between cells
        maze[2 * nr + 1, 2 * nc + 1] = PATH
        memory.append((nr, nc))
    return maze
