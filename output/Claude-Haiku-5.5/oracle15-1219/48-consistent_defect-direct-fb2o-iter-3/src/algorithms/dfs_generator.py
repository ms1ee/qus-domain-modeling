"""Depth-first search (recursive backtracker) maze generation."""

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import DIRECTIONS, normalize_size
from config import PATH_VALUE, WALL_VALUE


class DFSGenerator:
    """Generate a perfect (acyclic, connected) maze using randomized DFS.

    Cells sit at even matrix indices (2i, 2j); passages sit between them at
    the midpoint positions. Expansion starts from the top-left cell [0, 0].
    """

    def generate(self, size, rng: Optional[random.Random] = None) -> Dict[str, Any]:
        rows, cols = normalize_size(size)
        if rng is None:
            rng = random.Random()
        began = time.perf_counter()

        maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        n_r, n_c = (rows + 1) // 2, (cols + 1) // 2
        maze_state = np.zeros((n_r, n_c), dtype=np.uint8)  # 0 = unvisited, 1 = visited

        maze_state[0, 0] = 1
        maze_map[0, 0] = PATH_VALUE
        memory = [(0, 0)]  # DFS stack of cell coordinates

        while memory:
            ci, cj = memory[-1]
            options = []
            for di, dj in DIRECTIONS:
                ni, nj = ci + di, cj + dj
                if 0 <= ni < n_r and 0 <= nj < n_c and maze_state[ni, nj] == 0:
                    options.append((ni, nj))
            if not options:
                memory.pop()  # backtrack
                continue
            ni, nj = rng.choice(options)
            maze_state[ni, nj] = 1
            maze_map[2 * ni, 2 * nj] = PATH_VALUE
            # Open the wall between (ci, cj) and (ni, nj); its index is the midpoint.
            maze_map[ci + ni, cj + nj] = PATH_VALUE
            memory.append((ni, nj))

        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze_map,
            "maze_state": maze_state,
            "generation_time": elapsed,
        }
