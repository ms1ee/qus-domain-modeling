"""Depth-first (recursive backtracker) maze generation."""

import time

import numpy as np

from algorithms.common import parse_point
from config import PATH, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(rows, cols, start_point=(0, 0), rng=None):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows: number of cell rows (positive int).
        cols: number of cell columns (positive int).
        start_point: starting cell [row, col] in cell coordinates.
        rng: optional numpy.random.Generator.

    Returns:
        dict with keys maze_matrix (uint8 ndarray), start_point and end_point
        (matrix coordinates [row, col]) and generation_time (seconds).

    Raises:
        ValueError for invalid dimensions or start coordinates.
    """
    if isinstance(rows, bool) or isinstance(cols, bool):
        raise ValueError("rows and cols must be integers")
    if rows < 1 or cols < 1:
        raise ValueError(f"rows and cols must be positive, got {rows}x{cols}")
    sr, sc = parse_point(start_point, (rows, cols), "start_point")
    rng = rng if rng is not None else np.random.default_rng()

    t0 = time.perf_counter()
    # maze_map: the actual maze shape (walls and passages).
    maze_map = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
    # maze_state: visit status per cell.
    maze_state = np.zeros((rows, cols), dtype=bool)
    # memory: DFS stack of cells.
    memory = [(sr, sc)]
    maze_state[sr, sc] = True
    maze_map[2 * sr + 1, 2 * sc + 1] = PATH

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                candidates.append((dr, dc))
        if not candidates:
            memory.pop()
            continue
        dr, dc = candidates[int(rng.integers(len(candidates)))]
        nr, nc = r + dr, c + dc
        maze_state[nr, nc] = True
        maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = PATH
        maze_map[2 * nr + 1, 2 * nc + 1] = PATH
        memory.append((nr, nc))
    elapsed = time.perf_counter() - t0

    return {
        "maze_matrix": maze_map,
        "start_point": [2 * sr + 1, 2 * sc + 1],
        "end_point": [2 * rows - 1, 2 * cols - 1],
        "generation_time": elapsed,
    }
