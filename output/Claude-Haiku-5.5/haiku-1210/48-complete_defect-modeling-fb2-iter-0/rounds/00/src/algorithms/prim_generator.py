"""Prim's algorithm based maze generation."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import MOVES, prepare_generation

# A frontier wall: (wall_row, wall_col, target_cell_row, target_cell_col)
FrontierWall = Tuple[int, int, int, int]


class PrimGenerator:
    """Generates a perfect maze with Prim's randomized algorithm.

    Attributes:
        size: side length of the generated matrix.
        start_point: start coordinate in matrix space.
        visit_flags: boolean visit status per logical cell.
        wall_status: uint8 matrix (1 = wall, 0 = opened).
        memory: list of frontier walls waiting to be considered.
        generation_time: seconds spent generating the last maze.
    """

    def __init__(self) -> None:
        self.size: Optional[int] = None
        self.start_point: Optional[List[int]] = None
        self.visit_flags: Optional[np.ndarray] = None
        self.wall_status: Optional[np.ndarray] = None
        self.memory: List[FrontierWall] = []
        self.generation_time: float = 0.0

    def _add_frontier(self, cell_row: int, cell_col: int, cells: int) -> None:
        """Add walls around a cell that lead to unvisited cells."""
        for d_row, d_col in MOVES:
            n_row, n_col = cell_row + d_row, cell_col + d_col
            if 0 <= n_row < cells and 0 <= n_col < cells and not self.visit_flags[n_row, n_col]:
                wall = (2 * cell_row + 1 + d_row, 2 * cell_col + 1 + d_col, n_row, n_col)
                self.memory.append(wall)

    def generate(self, size, start_point=(0, 0), seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with keys maze_matrix, start_point, end_point, generation_time.
        Raises ValueError for invalid parameters.
        """
        layout = prepare_generation(size, start_point)
        rng = np.random.default_rng(seed)
        cells = layout.cells

        started = time.perf_counter()
        self.size = layout.size
        self.start_point = [layout.start_grid[0], layout.start_grid[1]]
        self.visit_flags = np.zeros((cells, cells), dtype=bool)
        self.wall_status = np.ones((layout.size, layout.size), dtype=np.uint8)

        s_row, s_col = layout.start_cell
        self.visit_flags[s_row, s_col] = True
        self.wall_status[layout.start_grid] = 0
        self.memory = []
        self._add_frontier(s_row, s_col, cells)

        while self.memory:
            index = int(rng.integers(len(self.memory)))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            w_row, w_col, t_row, t_col = self.memory.pop()
            if self.visit_flags[t_row, t_col]:
                continue
            self.wall_status[w_row, w_col] = 0
            self.wall_status[2 * t_row + 1, 2 * t_col + 1] = 0
            self.visit_flags[t_row, t_col] = True
            self._add_frontier(t_row, t_col, cells)

        self.generation_time = time.perf_counter() - started
        return {
            "maze_matrix": self.wall_status.copy(),
            "start_point": list(self.start_point),
            "end_point": [layout.end_grid[0], layout.end_grid[1]],
            "generation_time": self.generation_time,
        }
