"""Prim's algorithm maze generation.

Each cell is represented by a depth-5 vector:
    [visited_flag, wall_up, wall_down, wall_left, wall_right]
where wall flags are 1 when a wall still exists in that direction.
The frontier edges are stored in ``memory`` and one is chosen at random
on each step.
"""

import random
import time
from typing import Any, Dict, Optional, Sequence

import numpy as np

from algorithms.grid_utils import (
    DIRECTIONS,
    farthest_open_cell,
    normalize_point,
    normalize_size,
    snap_to_cell,
)
from config import DEFAULT_START_POINT, PATH, WALL


class PrimGenerator:
    """Generate perfect mazes with Prim's randomized algorithm."""

    algorithm_name = "prim"

    def generate(self, size, start_point: Sequence[int] = DEFAULT_START_POINT,
                 rng: Optional[random.Random] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            size: Maze dimensions, an int or (rows, cols).
            start_point: [row, column] start coordinate (default [0, 0]).
            rng: Optional random generator for reproducibility.

        Returns:
            Dict with keys maze_matrix (uint8 ndarray of 0/1), start_point,
            end_point, generation_time (seconds), memory_peak and algorithm.

        Raises:
            ValueError: If size or start_point is invalid.
        """
        rng = rng if rng is not None else random.Random()
        rows, cols = normalize_size(size)
        start = snap_to_cell(normalize_point(start_point, (rows, cols)))

        began = time.perf_counter()
        cell_rows, cell_cols = rows // 2, cols // 2
        # Depth-5 vector per cell: [visited, up, down, left, right].
        cell_state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
        cell_state[:, :, 1:] = 1

        memory = []  # frontier walls as (row, col, direction)

        def add_frontier(i_pos: int, j_pos: int) -> None:
            for direction, (d_i, d_j) in enumerate(DIRECTIONS):
                n_i, n_j = i_pos + d_i, j_pos + d_j
                if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and cell_state[n_i, n_j, 0] == 0:
                    memory.append((i_pos, j_pos, direction))

        s_i, s_j = (start[0] - 1) // 2, (start[1] - 1) // 2
        cell_state[s_i, s_j, 0] = 1
        add_frontier(s_i, s_j)
        memory_peak = len(memory)

        while memory:
            idx = rng.randrange(len(memory))
            memory[idx], memory[-1] = memory[-1], memory[idx]
            c_i, c_j, direction = memory.pop()
            d_i, d_j = DIRECTIONS[direction]
            n_i, n_j = c_i + d_i, c_j + d_j
            if cell_state[n_i, n_j, 0]:
                continue
            cell_state[c_i, c_j, direction + 1] = 0
            cell_state[n_i, n_j, (direction ^ 1) + 1] = 0
            cell_state[n_i, n_j, 0] = 1
            add_frontier(n_i, n_j)
            memory_peak = max(memory_peak, len(memory))

        # Convert the wall-status matrix into the standard maze format.
        maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        for i_pos in range(cell_rows):
            for j_pos in range(cell_cols):
                maze_map[2 * i_pos + 1, 2 * j_pos + 1] = PATH
                for direction, (d_i, d_j) in enumerate(DIRECTIONS):
                    if cell_state[i_pos, j_pos, direction + 1] == 0:
                        maze_map[2 * i_pos + 1 + d_i, 2 * j_pos + 1 + d_j] = PATH

        elapsed = time.perf_counter() - began
        end = farthest_open_cell(maze_map, start)
        return {
            "maze_matrix": maze_map,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": end,
            "generation_time": elapsed,
            "memory_peak": memory_peak,
            "algorithm": self.algorithm_name,
        }
