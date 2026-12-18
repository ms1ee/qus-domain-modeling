"""DFS (recursive backtracker) maze generation algorithm."""

import random
import time

import numpy as np

from algorithms.common import (
    build_cell_grid,
    farthest_point,
    resolve_size,
    snap_to_cell,
)
from config import DFS_DEFAULT_START, NEIGHBOR_OFFSETS, PATH_VALUE


class DFSGenerator:
    """Generates acyclic, connected mazes with depth-first search."""

    def generate(self, size, start_point=DFS_DEFAULT_START, seed=None):
        """Generate a maze.

        Args:
            size: int or [height, width].
            start_point: [row, col] starting coordinate (snapped to the nearest cell).
            seed: optional random seed for reproducibility.

        Returns:
            dict with maze_matrix (uint8 ndarray, 0 path / 1 wall), start_point,
            end_point and generation_time.
        """
        height, width = resolve_size(size)
        rows, cols = build_cell_grid(height, width, 0)
        start_i, start_j = snap_to_cell(start_point, height, width, rows, cols)
        n_rows, n_cols = len(rows), len(cols)
        rng = random.Random(seed)

        began = time.perf_counter()
        maze_map = np.ones((height, width), dtype=np.uint8)
        # maze_state: visit status of each logical cell (1 = visited).
        maze_state = np.zeros((n_rows, n_cols), dtype=np.uint8)
        # memory: DFS stack recording the current search state.
        memory = [(start_i, start_j)]
        maze_state[start_i, start_j] = 1
        maze_map[rows[start_i], cols[start_j]] = PATH_VALUE

        while memory:
            ci, cj = memory[-1]
            candidates = []
            for d_row, d_col in NEIGHBOR_OFFSETS:
                ni, nj = ci + d_row, cj + d_col
                if 0 <= ni < n_rows and 0 <= nj < n_cols and maze_state[ni, nj] == 0:
                    candidates.append((ni, nj, d_row, d_col))
            if not candidates:
                memory.pop()
                continue
            ni, nj, d_row, d_col = rng.choice(candidates)
            maze_state[ni, nj] = 1
            # Carve the wall between the two cells, then the target cell.
            maze_map[rows[ci] + d_row, cols[cj] + d_col] = PATH_VALUE
            maze_map[rows[ni], cols[nj]] = PATH_VALUE
            memory.append((ni, nj))
        elapsed = time.perf_counter() - began

        start = (rows[start_i], cols[start_j])
        end = farthest_point(maze_map, start)
        return {
            "maze_matrix": maze_map,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "generation_time": elapsed,
        }
