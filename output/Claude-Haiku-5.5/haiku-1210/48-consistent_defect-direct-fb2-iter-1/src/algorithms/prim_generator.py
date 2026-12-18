"""PRIM-style maze generation algorithm."""

import random
import time

import numpy as np

from algorithms.common import (
    build_cell_grid,
    farthest_point,
    resolve_size,
    snap_to_cell,
)
from config import NEIGHBOR_OFFSETS, PRIM_DEFAULT_START, PATH_VALUE, WALL_VALUE

# Index of each wall direction inside the per-cell state vector.
# Vector layout: [visited, wall_up, wall_down, wall_left, wall_right]
DIRECTION_INDEX = {direction: index + 1 for index, direction in enumerate(NEIGHBOR_OFFSETS)}


def _frontier_walls(i, j, n_rows, n_cols):
    """Return the walls of cell (i, j) that lead to in-bounds cells."""
    walls = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        ni, nj = i + d_row, j + d_col
        if 0 <= ni < n_rows and 0 <= nj < n_cols:
            walls.append((i, j, d_row, d_col))
    return walls


class PrimGenerator:
    """Generates acyclic, connected mazes with a randomized Prim's frontier expansion."""

    def generate(self, size, start_point=PRIM_DEFAULT_START, seed=None):
        """Generate a maze.

        Args:
            size: int or [height, width] (each dimension must be at least 2).
            start_point: [row, col] starting coordinate (snapped to the nearest cell).
            seed: optional random seed for reproducibility.

        Returns:
            dict with maze_matrix (int32 ndarray, 0 path / 1 wall), start_point,
            end_point and generation_time.
        """
        height, width = resolve_size(size)
        if height < 2 or width < 2:
            raise ValueError("maze size must be at least 2x2 for PRIM generation")
        rows, cols = build_cell_grid(height, width, 1)
        start_i, start_j = snap_to_cell(start_point, height, width, rows, cols)
        n_rows, n_cols = len(rows), len(cols)
        rng = random.Random(seed)

        began = time.perf_counter()
        maze_state = np.zeros((n_rows, n_cols, 5), dtype=np.uint8)
        maze_state[:, :, 1:] = 1  # all four walls start closed
        memory = []  # frontier walls (opened-wall candidates)

        maze_state[start_i, start_j, 0] = 1
        memory.extend(_frontier_walls(start_i, start_j, n_rows, n_cols))
        while memory:
            index = rng.randrange(len(memory))
            memory[index], memory[-1] = memory[-1], memory[index]
            ci, cj, d_row, d_col = memory.pop()
            ni, nj = ci + d_row, cj + d_col
            if maze_state[ni, nj, 0]:
                continue
            maze_state[ci, cj, DIRECTION_INDEX[(d_row, d_col)]] = 0
            maze_state[ni, nj, DIRECTION_INDEX[(-d_row, -d_col)]] = 0
            maze_state[ni, nj, 0] = 1
            memory.extend(_frontier_walls(ni, nj, n_rows, n_cols))

        # Convert the wall-status structure into the standard maze matrix.
        maze_map = np.full((height, width), WALL_VALUE, dtype=np.int32)
        for i in range(n_rows):
            for j in range(n_cols):
                maze_map[rows[i], cols[j]] = PATH_VALUE
                if j + 1 < n_cols and maze_state[i, j, DIRECTION_INDEX[(0, 1)]] == 0:
                    maze_map[rows[i], cols[j] + 1] = PATH_VALUE
                if i + 1 < n_rows and maze_state[i, j, DIRECTION_INDEX[(1, 0)]] == 0:
                    maze_map[rows[i] + 1, cols[j]] = PATH_VALUE
        elapsed = time.perf_counter() - began

        start = (rows[start_i], cols[start_j])
        end = farthest_point(maze_map, start)
        return {
            "maze_matrix": maze_map,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "generation_time": elapsed,
        }
