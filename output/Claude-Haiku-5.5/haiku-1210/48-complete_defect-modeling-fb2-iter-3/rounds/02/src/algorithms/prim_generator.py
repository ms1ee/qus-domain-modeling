"""Prim's algorithm maze generation."""

import random
from typing import List, Optional, Tuple

import numpy as np

from .common import OPEN_VALUE, WALL_VALUE

CELL_DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates perfect mazes with Prim's randomised algorithm.

    ``vector`` holds the wall status of every matrix position (0 open,
    1 wall), ``visit_flags`` marks visited cells and ``memory`` stores the
    frontier walls as (wall_position, target_cell) pairs.
    """

    name = "prim"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.vector: Optional[np.ndarray] = None
        self.visit_flags: Optional[np.ndarray] = None
        self.memory: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []

    def generate(self, rows: int, cols: int, start_cell: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of shape (rows, cols) starting from ``start_cell``."""
        self.vector = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.visit_flags = np.zeros((rows, cols), dtype=np.uint8)
        self.memory = []

        self._open_cell(start_cell[0], start_cell[1], rows, cols)
        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            wall, target = self.memory.pop()
            if self.visit_flags[target]:
                continue
            self.vector[wall] = OPEN_VALUE
            self._open_cell(target[0], target[1], rows, cols)

        return self.vector

    def _open_cell(self, row: int, col: int, rows: int, cols: int) -> None:
        """Mark a cell as visited and record its frontier walls in memory."""
        self.visit_flags[row, col] = 1
        self.vector[row, col] = OPEN_VALUE
        for d_row, d_col in CELL_DIRECTIONS:
            wall = (row + d_row, col + d_col)
            target = (row + 2 * d_row, col + 2 * d_col)
            if 0 <= target[0] < rows and 0 <= target[1] < cols and not self.visit_flags[target]:
                self.memory.append((wall, target))
