"""Depth-first search (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import (
    NEIGHBOR_OFFSETS,
    check_bounds,
    effective_shape,
    parse_point,
    snap_to_cell,
    validate_size,
)
from config import DFS_DEFAULT_START


class DFSGenerator:
    """Generates perfect (acyclic and connected) mazes using a DFS memory stack.

    The maze_map matrix holds the maze shape (0 = path, 1 = wall) and the
    maze_state matrix holds the visit status of every cell. The memory list
    stores the DFS stack; unvisited neighbours are chosen at random.
    """

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze.

        Args:
            size: int or [rows, cols]. Even dimensions are reduced by one.
            start_point: [row, col] start position in matrix coordinates
                (default [0, 0], snapped to the nearest cell).
            rng: optional random.Random instance for reproducibility.

        Returns:
            dict with maze_matrix (uint8 ndarray), start_point, end_point,
            and generation_time (seconds).
        """
        rows, cols = validate_size(size)
        n_rows, n_cols = effective_shape(rows, cols)
        if start_point is None:
            start_point = DFS_DEFAULT_START
        start = parse_point(start_point, "start_point")
        check_bounds(start, n_rows, n_cols, "start_point")
        mr, mc = snap_to_cell(start, n_rows, n_cols)
        if rng is None:
            rng = random.Random()

        began = time.perf_counter()
        cell_rows, cell_cols = (n_rows - 1) // 2, (n_cols - 1) // 2
        maze_map = np.ones((n_rows, n_cols), dtype=np.uint8)
        maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)

        s_i, s_j = (mr - 1) // 2, (mc - 1) // 2
        memory = [(s_i, s_j)]
        maze_state[s_i, s_j] = True
        maze_map[mr, mc] = 0

        while memory:
            ci, cj = memory[-1]
            options = []
            for d_i, d_j in NEIGHBOR_OFFSETS:
                ni, nj = ci + d_i, cj + d_j
                if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not maze_state[ni, nj]:
                    options.append((d_i, d_j, ni, nj))
            if not options:
                memory.pop()
                continue
            d_i, d_j, ni, nj = rng.choice(options)
            maze_state[ni, nj] = True
            # Carve the wall between the two cells, then the new cell itself.
            maze_map[2 * ci + 1 + d_i, 2 * cj + 1 + d_j] = 0
            maze_map[2 * ni + 1, 2 * nj + 1] = 0
            memory.append((ni, nj))

        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze_map,
            "start_point": [mr, mc],
            "end_point": [n_rows - 2, n_cols - 2],
            "generation_time": elapsed,
        }
