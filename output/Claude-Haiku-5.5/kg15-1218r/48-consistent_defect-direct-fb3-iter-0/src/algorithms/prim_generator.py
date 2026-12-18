"""Prim-style randomised maze generation using a wall-status grid."""

import random
import time

import numpy as np

from algorithms.common import (
    check_bounds,
    effective_shape,
    parse_point,
    snap_to_cell,
    validate_size,
)
from config import PRIM_DEFAULT_START

# Wall indices and their offsets: North, East, South, West.
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))


class PrimGenerator:
    """Generates perfect mazes with Prim's frontier-based algorithm.

    Each cell stores a visit flag (kept in a boolean matrix) and the status
    of its four walls, forming a depth-3 wall-status grid of shape
    (cell_rows, cell_cols, 4). Opened walls are recorded in memory, and the
    wall-status grid is then converted into the standard maze matrix.
    """

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze.

        Args:
            size: int or [rows, cols]. Even dimensions are reduced by one.
            start_point: [row, col] start position in matrix coordinates
                (default [1, 1]).
            rng: optional random.Random instance for reproducibility.

        Returns:
            dict with maze_matrix (int32 ndarray), start_point, end_point,
            and generation_time (seconds).
        """
        rows, cols = validate_size(size)
        n_rows, n_cols = effective_shape(rows, cols)
        if start_point is None:
            start_point = PRIM_DEFAULT_START
        start = parse_point(start_point, "start_point")
        check_bounds(start, n_rows, n_cols, "start_point")
        mr, mc = snap_to_cell(start, n_rows, n_cols)
        if rng is None:
            rng = random.Random()

        began = time.perf_counter()
        cell_rows, cell_cols = (n_rows - 1) // 2, (n_cols - 1) // 2

        # walls[i, j, d] is True while the wall on side d of cell (i, j) exists.
        walls = np.ones((cell_rows, cell_cols, 4), dtype=bool)
        visited = np.zeros((cell_rows, cell_cols), dtype=bool)
        frontier = []
        memory = []  # opened walls as (row, col, direction)

        def add_frontier(ci, cj):
            for d, (d_i, d_j) in enumerate(DIRECTIONS):
                ni, nj = ci + d_i, cj + d_j
                if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not visited[ni, nj]:
                    frontier.append((ci, cj, d))

        s_i, s_j = (mr - 1) // 2, (mc - 1) // 2
        visited[s_i, s_j] = True
        add_frontier(s_i, s_j)

        while frontier:
            idx = rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            ci, cj, d = frontier.pop()
            d_i, d_j = DIRECTIONS[d]
            ni, nj = ci + d_i, cj + d_j
            if visited[ni, nj]:
                continue
            walls[ci, cj, d] = False
            walls[ni, nj, (d + 2) % 4] = False
            memory.append((ci, cj, d))
            visited[ni, nj] = True
            add_frontier(ni, nj)

        # Convert the wall-status grid into the standard maze format.
        maze_map = np.ones((n_rows, n_cols), dtype=np.int32)
        for i in range(cell_rows):
            for j in range(cell_cols):
                maze_map[2 * i + 1, 2 * j + 1] = 0
                for d, (d_i, d_j) in enumerate(DIRECTIONS):
                    if not walls[i, j, d]:
                        maze_map[2 * i + 1 + d_i, 2 * j + 1 + d_j] = 0

        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze_map,
            "start_point": [mr, mc],
            "end_point": [n_rows - 2, n_cols - 2],
            "generation_time": elapsed,
            "opened_walls": len(memory),
        }
