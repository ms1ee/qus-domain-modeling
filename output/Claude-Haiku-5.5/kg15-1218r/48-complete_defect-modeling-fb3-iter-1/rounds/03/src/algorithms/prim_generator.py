"""Prim's algorithm based maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS, OPEN, WALL


class PrimGenerator:
    """Generates mazes with a randomized Prim's algorithm.

    Attributes:
        visit_flags: boolean matrix marking cells already part of the maze.
        wall_status: boolean matrix, True where a wall is still closed.
        memory: frontier list of recorded candidate walls, stored as
            (wall_row, wall_col, cell_row, cell_col).
    """

    algorithm_name = "prim"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.visit_flags: Optional[np.ndarray] = None
        self.wall_status: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int, int, int]] = []

    def generate(self, rows: int, cols: int, start_point: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of shape (rows, cols) starting from an odd cell.

        Returns:
            uint8 matrix with values 0 (open) and 1 (wall).
        """
        start_row, start_col = start_point
        maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        visit_flags = np.zeros((rows, cols), dtype=bool)
        wall_status = np.ones((rows, cols), dtype=bool)
        self.visit_flags = visit_flags
        self.wall_status = wall_status
        self.memory = []

        def open_cell(row: int, col: int) -> None:
            visit_flags[row, col] = True
            maze_map[row, col] = OPEN
            wall_status[row, col] = False
            for d_row, d_col in DIRECTIONS:
                w_row, w_col = row + d_row, col + d_col
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and not visit_flags[n_row, n_col]:
                    self.memory.append((w_row, w_col, n_row, n_col))

        open_cell(start_row, start_col)
        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            w_row, w_col, n_row, n_col = self.memory.pop()
            if visit_flags[n_row, n_col]:
                continue
            maze_map[w_row, w_col] = OPEN
            wall_status[w_row, w_col] = False
            open_cell(n_row, n_col)

        return maze_map
