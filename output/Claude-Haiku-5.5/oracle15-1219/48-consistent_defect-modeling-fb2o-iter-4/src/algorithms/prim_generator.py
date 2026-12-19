"""Prim's algorithm maze generation using a wall-status cell vector."""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

Cell = Tuple[int, int]
# Up, down, left, right.
_DIRECTIONS: Tuple[Cell, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
_OPPOSITE = (1, 0, 3, 2)


class PrimGenerator:
    """Generate a perfect maze with randomized Prim's algorithm.

    ``cell_vector`` has shape ``(cells, cells, 5)``. Index 0 is the visit flag;
    indices 1-4 hold the status of the up, down, left and right walls
    (``1`` = closed wall, ``0`` = opened).
    ``memory`` holds the frontier of candidate walls as ``(row, col, direction)``.
    """

    def __init__(self, size: int, rng: random.Random | None = None) -> None:
        self.size = int(size)
        self.cells = (self.size - 1) // 2
        self.cell_vector = np.zeros((self.cells, self.cells, 5), dtype=np.uint8)
        self.cell_vector[:, :, 1:] = 1
        self.memory: List[Tuple[int, int, int]] = []
        self.rng = rng if rng is not None else random.Random()

    def _push_walls(self, row: int, col: int) -> None:
        n = self.cells
        for direction, (d_row, d_col) in enumerate(_DIRECTIONS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < n and 0 <= n_col < n:
                self.memory.append((row, col, direction))

    def generate(self, start_cell: Cell) -> np.ndarray:
        """Grow the maze from ``start_cell`` and return the int32 maze matrix."""
        start_row, start_col = start_cell
        self.cell_vector[start_row, start_col, 0] = 1
        self.memory = []
        self._push_walls(start_row, start_col)

        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            row, col, direction = self.memory.pop()
            d_row, d_col = _DIRECTIONS[direction]
            n_row, n_col = row + d_row, col + d_col
            if self.cell_vector[n_row, n_col, 0]:
                continue
            self.cell_vector[row, col, direction + 1] = 0
            self.cell_vector[n_row, n_col, _OPPOSITE[direction] + 1] = 0
            self.cell_vector[n_row, n_col, 0] = 1
            self._push_walls(n_row, n_col)
        return self.to_matrix()

    def to_matrix(self) -> np.ndarray:
        """Convert the wall-status vector into a standard int32 maze matrix."""
        n = self.cells
        matrix = np.ones((self.size, self.size), dtype=np.int32)
        for row in range(n):
            for col in range(n):
                matrix[2 * row + 1, 2 * col + 1] = 0
                for direction, (d_row, d_col) in enumerate(_DIRECTIONS):
                    if self.cell_vector[row, col, direction + 1] == 0:
                        matrix[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
        return matrix
