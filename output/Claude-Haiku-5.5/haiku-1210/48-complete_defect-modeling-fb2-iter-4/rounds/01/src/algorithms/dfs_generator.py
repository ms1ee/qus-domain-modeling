"""Depth-first (recursive backtracker) maze generation."""

import random
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    PASSAGE,
    cell_grid_shape,
    cell_to_matrix,
    check_in_bounds,
    parse_point,
    parse_size,
    start_cell_from_point,
)


class DFSMazeGenerator:
    """Generate perfect mazes with a randomized DFS using an explicit memory stack."""

    algorithm_name = "dfs"

    def __init__(self, seed: Optional[int] = None):
        self.rng = random.Random(seed)
        self.memory: List[Tuple[int, int]] = []
        self.maze_state: Optional[np.ndarray] = None

    def generate(self, size, start_point=(0, 0)) -> Dict[str, object]:
        """Generate a maze of the given size starting from start_point.

        Returns a dict with maze_matrix (uint8 0/1), generation_time,
        start_point and end_point ([row, column] lists).
        """
        rows, cols = parse_size(size)
        point = parse_point(start_point, "start_point")
        check_in_bounds(point, rows, cols, "start_point")

        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)
        self.memory = []

        began = time.perf_counter()
        sr, sc = start_cell_from_point(point, rows, cols)
        self.maze_state[sr, sc] = True
        mr, mc = cell_to_matrix((sr, sc))
        maze_map[mr, mc] = PASSAGE
        self.memory.append((sr, sc))

        while self.memory:
            cr, cc = self.memory[-1]
            unvisited = []
            for dr, dc in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if (0 <= nr < cell_rows and 0 <= nc < cell_cols
                        and not self.maze_state[nr, nc]):
                    unvisited.append((nr, nc))
            if not unvisited:
                self.memory.pop()
                continue
            nr, nc = self.rng.choice(unvisited)
            self.maze_state[nr, nc] = True
            wall_r, wall_c = 2 * cr + 1 + (nr - cr), 2 * cc + 1 + (nc - cc)
            maze_map[wall_r, wall_c] = PASSAGE
            mr, mc = cell_to_matrix((nr, nc))
            maze_map[mr, mc] = PASSAGE
            self.memory.append((nr, nc))
        elapsed = time.perf_counter() - began

        end_r, end_c = cell_to_matrix((cell_rows - 1, cell_cols - 1))
        return {
            "maze_matrix": maze_map,
            "generation_time": float(elapsed),
            "start_point": [int(2 * sr + 1), int(2 * sc + 1)],
            "end_point": [int(end_r), int(end_c)],
        }
