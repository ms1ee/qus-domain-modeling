"""Depth-first search (recursive backtracker) maze generation."""

import time

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE
from algorithms.common import (
    cell_grid_shape,
    find_farthest_point,
    resolve_size,
    resolve_start_cell,
)


class DFSGenerator:
    """Generate perfect mazes with an iterative DFS using an explicit memory stack."""

    name = "dfs"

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
        # maze_map: the maze shape (1 = wall, 0 = path)
        maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        # maze_state: visit status of each cell
        maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

        sr, sc = start[0] // 2, start[1] // 2
        maze_state[sr, sc] = 1
        maze_map[2 * sr, 2 * sc] = PATH_VALUE
        memory = [(sr, sc)]

        while memory:
            cr, cc = memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and maze_state[nr, nc] == 0:
                    options.append((dr, dc))
            if not options:
                memory.pop()
                continue
            dr, dc = options[int(rng.integers(len(options)))]
            nr, nc = cr + dr, cc + dc
            # carve the wall between the two cells and the neighbour cell itself
            maze_map[2 * cr + dr, 2 * cc + dc] = PATH_VALUE
            maze_map[2 * nr, 2 * nc] = PATH_VALUE
            maze_state[nr, nc] = 1
            memory.append((nr, nc))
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
