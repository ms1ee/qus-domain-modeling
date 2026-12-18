"""DFS (recursive backtracker) maze generation.

The maze uses a cell grid: cells live on even coordinates and walls/passages
on odd positions. ``maze_map`` holds the maze (0 = path, 1 = wall) and
``maze_state`` holds the visit status of every cell.
"""

import time

import numpy as np

from algorithms.common import find_farthest_cell, resolve_generation_start, validate_size

_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs(size, start_point=None, seed=None):
    """Generate a perfect maze with depth-first search.

    Args:
        size: maze dimension (the matrix is size x size).
        start_point: [row, col] starting point; None means [0, 0].
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_matrix (uint8, values 0/1), start_point, end_point,
        generation_time, and memory_peak (maximum DFS stack depth).
    """
    size = validate_size(size)
    start = resolve_generation_start(start_point, size)
    rng = np.random.default_rng(seed)

    began = time.perf_counter()
    maze_map = np.ones((size, size), dtype=np.uint8)
    maze_state = np.zeros((size, size), dtype=np.uint8)

    memory = [start]  # DFS state stack
    maze_state[start] = 1
    maze_map[start] = 0
    memory_peak = 1

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in _STEPS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < size and 0 <= nc < size and maze_state[nr, nc] == 0:
                candidates.append((nr, nc))
        if not candidates:
            memory.pop()
            continue
        nr, nc = candidates[int(rng.integers(len(candidates)))]
        maze_map[(r + nr) // 2, (c + nc) // 2] = 0  # carve the wall between cells
        maze_map[nr, nc] = 0
        maze_state[nr, nc] = 1
        memory.append((nr, nc))
        memory_peak = max(memory_peak, len(memory))

    elapsed = time.perf_counter() - began
    end = find_farthest_cell(maze_map == 0, start)
    return {
        "maze_matrix": maze_map,
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": float(elapsed),
        "memory_peak": int(memory_peak),
    }
