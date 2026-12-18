"""Prim's algorithm maze generation."""

import time

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE
from algorithms.common import (
    cell_grid_shape,
    find_farthest_point,
    resolve_size,
    resolve_start_cell,
)

# Index of the opposite direction for each entry in DIRECTIONS
OPPOSITE = (1, 0, 3, 2)


class PrimGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    Cell state is a vector of depth 5 per cell:
      index 0    -> visited flag
      index 1..4 -> wall status toward up, down, left, right (1 = wall present)
    """

    name = "prim"

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols).
            start_point: [row, col] start; snapped to the nearest cell position.
            seed: optional random seed.

        Returns:
            dict with maze_matrix (uint8 0/1), start_point, end_point,
            generation_time, algorithm and size.
        """
        if start_point is None:
            start_point = [0, 0]
        rows, cols = resolve_size(size)
        start = resolve_start_cell(start_point, rows, cols)
        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        rng = np.random.default_rng(seed)

        t0 = time.perf_counter()
        state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
        state[:, :, 1:] = 1  # all walls present initially

        sr, sc = start[0] // 2, start[1] // 2
        state[sr, sc, 0] = 1
        frontier = []  # memory: candidate walls (cell_r, cell_c, direction)

        def add_frontier(cr, cc):
            for d, (dr, dc) in enumerate(DIRECTIONS):
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not state[nr, nc, 0]:
                    frontier.append((cr, cc, d))

        add_frontier(sr, sc)
        while frontier:
            idx = int(rng.integers(len(frontier)))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            cr, cc, d = frontier.pop()
            dr, dc = DIRECTIONS[d]
            nr, nc = cr + dr, cc + dc
            if state[nr, nc, 0]:
                continue
            state[cr, cc, 1 + d] = 0
            state[nr, nc, 1 + OPPOSITE[d]] = 0
            state[nr, nc, 0] = 1
            add_frontier(nr, nc)

        # Convert the wall-status matrix into the standard maze format
        maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        for cr in range(cell_rows):
            for cc in range(cell_cols):
                maze_map[2 * cr, 2 * cc] = PATH_VALUE
                for d in (1, 3):  # down and right passages cover every connection once
                    if state[cr, cc, 1 + d] == 0:
                        dr, dc = DIRECTIONS[d]
                        maze_map[2 * cr + dr, 2 * cc + dc] = PATH_VALUE
        elapsed = time.perf_counter() - t0

        end = find_farthest_point(maze_map, start)
        return {
            "maze_matrix": maze_map,
            "start_point": start,
            "end_point": end,
            "generation_time": float(elapsed),
            "algorithm": self.name,
            "size": [rows, cols],
        }
