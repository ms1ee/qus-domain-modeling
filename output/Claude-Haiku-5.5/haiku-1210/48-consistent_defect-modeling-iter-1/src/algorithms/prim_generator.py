"""Prim's algorithm maze generation based on opening walls between cells."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.generation_utils import cell_count, resolve_size, resolve_start_point

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generate a perfect maze with randomized Prim's algorithm.

    cell_vector has depth 3 per cell:
        [0] visited flag
        [1] east wall open (1) or closed (0)
        [2] south wall open (1) or closed (0)
    The west and north walls are derived from the neighbouring cells.

    memory records every opened wall as (row1, col1, row2, col2) in cell indices.
    """

    ALGORITHM_NAME = "PRIM"

    def __init__(self, size, start_point=None, seed: Optional[int] = None) -> None:
        self.size = resolve_size(size)
        self.cells = cell_count(self.size)
        if start_point is None:
            start_point = [1, 1]
        self.start_point: List[int] = resolve_start_point(self.size, start_point)
        self.memory: List[Tuple[int, int, int, int]] = []
        self.cell_vector: Optional[np.ndarray] = None
        self._rng = random.Random(seed)

    @property
    def end_point(self) -> List[int]:
        """Bottom-right cell in matrix coordinates."""
        last = 2 * (self.cells - 1) + 1
        return [last, last]

    def generate(self) -> np.ndarray:
        """Build the maze and return the int32 matrix (0 = passage, 1 = wall)."""
        n = self.cells
        maze = np.ones((self.size, self.size), dtype=np.int32)
        vector = np.zeros((n, n, 3), dtype=np.uint8)
        self.memory = []

        start_row, start_col = self.start_point
        start_cell = (start_row // 2, start_col // 2)
        maze[start_row, start_col] = 0
        vector[start_cell[0], start_cell[1], 0] = 1

        frontier: List[Tuple[int, int, int, int]] = []
        self._add_frontier(frontier, start_cell, n)

        while frontier:
            index = self._rng.randrange(len(frontier))
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            cell_row, cell_col, d_row, d_col = frontier.pop()
            n_row, n_col = cell_row + d_row, cell_col + d_col
            if vector[n_row, n_col, 0]:
                continue

            maze[2 * cell_row + 1 + d_row, 2 * cell_col + 1 + d_col] = 0
            maze[2 * n_row + 1, 2 * n_col + 1] = 0
            self._record_open_wall(vector, cell_row, cell_col, n_row, n_col)
            self.memory.append((cell_row, cell_col, n_row, n_col))

            vector[n_row, n_col, 0] = 1
            self._add_frontier(frontier, (n_row, n_col), n)

        self.cell_vector = vector
        return maze

    @staticmethod
    def _add_frontier(
        frontier: List[Tuple[int, int, int, int]], cell: Tuple[int, int], n: int
    ) -> None:
        """Add all in-bounds walls around ``cell`` to the frontier."""
        cell_row, cell_col = cell
        for d_row, d_col in DIRECTIONS:
            if 0 <= cell_row + d_row < n and 0 <= cell_col + d_col < n:
                frontier.append((cell_row, cell_col, d_row, d_col))

    @staticmethod
    def _record_open_wall(
        vector: np.ndarray, row1: int, col1: int, row2: int, col2: int
    ) -> None:
        """Store an opened wall in the cell vector on the lower-index side."""
        if row1 == row2:
            left = min(col1, col2)
            vector[row1, left, 1] = 1
        else:
            top = min(row1, row2)
            vector[top, col1, 2] = 1
