"""Prim's algorithm maze generation."""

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


class PrimMazeGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    visit_flags is a flat vector over logical cells marking visited cells.
    memory holds candidate walls as (from_row, from_col, to_row, to_col)
    tuples between a visited cell and an unvisited neighbour; a random
    candidate is opened on each step, which guarantees connectivity.
    """

    algorithm_name = "prim"

    def __init__(self, seed: Optional[int] = None):
        self.rng = random.Random(seed)
        self.memory: List[Tuple[int, int, int, int]] = []
        self.visit_flags: Optional[np.ndarray] = None

    def _add_frontier(self, cr: int, cc: int, cell_rows: int, cell_cols: int) -> None:
        for dr, dc in DIRECTIONS:
            nr, nc = cr + dr, cc + dc
            if (0 <= nr < cell_rows and 0 <= nc < cell_cols
                    and not self.visit_flags[nr * cell_cols + nc]):
                self.memory.append((cr, cc, nr, nc))

    def generate(self, size, start_point=(0, 0)) -> Dict[str, object]:
        """Generate a maze of the given size starting from start_point."""
        rows, cols = parse_size(size)
        point = parse_point(start_point, "start_point")
        check_in_bounds(point, rows, cols, "start_point")

        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.visit_flags = np.zeros(cell_rows * cell_cols, dtype=bool)
        self.memory = []

        began = time.perf_counter()
        sr, sc = start_cell_from_point(point, rows, cols)
        self.visit_flags[sr * cell_cols + sc] = True
        mr, mc = cell_to_matrix((sr, sc))
        maze_map[mr, mc] = PASSAGE
        self._add_frontier(sr, sc, cell_rows, cell_cols)

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            cr, cc, nr, nc = self.memory.pop()
            if self.visit_flags[nr * cell_cols + nc]:
                continue
            wall_r, wall_c = 2 * cr + 1 + (nr - cr), 2 * cc + 1 + (nc - cc)
            maze_map[wall_r, wall_c] = PASSAGE
            mr, mc = cell_to_matrix((nr, nc))
            maze_map[mr, mc] = PASSAGE
            self.visit_flags[nr * cell_cols + nc] = True
            self._add_frontier(nr, nc, cell_rows, cell_cols)
        elapsed = time.perf_counter() - began

        end_r, end_c = cell_to_matrix((cell_rows - 1, cell_cols - 1))
        return {
            "maze_matrix": maze_map,
            "generation_time": float(elapsed),
            "start_point": [int(2 * sr + 1), int(2 * sc + 1)],
            "end_point": [int(end_r), int(end_c)],
        }
