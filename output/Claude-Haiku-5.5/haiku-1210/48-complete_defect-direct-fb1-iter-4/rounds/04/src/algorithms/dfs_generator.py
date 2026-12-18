"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random
from typing import List, Sequence, Tuple

import numpy as np

from algorithms.common import STEPS_2


def generate_dfs_maze(rows: int, cols: int, start_point: Sequence[int],
                      rng: random.Random) -> np.ndarray:
    """Generate a perfect maze with iterative DFS starting from start_point.

    The start point must already lie on the cell grid (even row and column).
    Returns a uint8 matrix where 0 is open and 1 is wall.
    """
    maze_map = np.ones((rows, cols), dtype=np.uint8)      # maze shape
    maze_state = np.zeros((rows, cols), dtype=np.uint8)   # visit status: 0 unvisited, 1 visited

    sr, sc = int(start_point[0]), int(start_point[1])
    maze_map[sr, sc] = 0
    maze_state[sr, sc] = 1
    memory: List[Tuple[int, int]] = [(sr, sc)]

    while memory:
        r, c = memory[-1]
        candidates = []
        for dr, dc in STEPS_2:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                candidates.append((nr, nc, r + dr // 2, c + dc // 2))
        if candidates:
            nr, nc, wr, wc = rng.choice(candidates)
            maze_map[wr, wc] = 0
            maze_map[nr, nc] = 0
            maze_state[nr, nc] = 1
            memory.append((nr, nc))
        else:
            memory.pop()
    return maze_map
