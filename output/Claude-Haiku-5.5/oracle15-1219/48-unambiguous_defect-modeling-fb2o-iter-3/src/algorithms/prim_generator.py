"""Prim's algorithm maze generation."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.base import DIRECTIONS


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm.

    Attributes:
        cell_vector: one entry per cell, each a list of depth 5:
            [row, col, visited_flag, passage_north, passage_west]
            where passage_north / passage_west record an open link to the
            upper / left neighbour cell.
        wall_status: boolean matrix of the maze shape (True = wall).
        memory: frontier list of walls as (cell_r, cell_c, dr, dc).
    """

    algorithm_name = "prim"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.cell_vector: List[List] = []
        self.wall_status: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int, int, int]] = []
        self._cell_rows = 0
        self._cell_cols = 0

    def _index(self, r: int, c: int) -> int:
        return r * self._cell_cols + c

    def _visited(self, r: int, c: int) -> bool:
        return bool(self.cell_vector[self._index(r, c)][2])

    def _visit(self, r: int, c: int) -> None:
        self.cell_vector[self._index(r, c)][2] = True
        self.wall_status[2 * r + 1, 2 * c + 1] = False

    def _add_frontier(self, r: int, c: int) -> None:
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self._cell_rows and 0 <= nc < self._cell_cols and not self._visited(nr, nc):
                self.memory.append((r, c, dr, dc))

    def _connect(self, r: int, c: int, dr: int, dc: int) -> None:
        nr, nc = r + dr, c + dc
        self.wall_status[2 * r + 1 + dr, 2 * c + 1 + dc] = False
        self._visit(nr, nc)
        lr, lc = max(r, nr), max(c, nc)  # lower/right cell of the pair
        flag = 3 if dr != 0 else 4
        self.cell_vector[self._index(lr, lc)][flag] = True

    def generate(self, cell_rows: int, cell_cols: int, start_cell: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of (2*cell_rows+1, 2*cell_cols+1) matrix shape."""
        self._cell_rows, self._cell_cols = cell_rows, cell_cols
        rows, cols = 2 * cell_rows + 1, 2 * cell_cols + 1
        self.wall_status = np.ones((rows, cols), dtype=bool)
        self.cell_vector = [
            [r, c, False, False, False] for r in range(cell_rows) for c in range(cell_cols)
        ]
        self.memory = []

        sr, sc = start_cell
        self._visit(sr, sc)
        self._add_frontier(sr, sc)
        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            r, c, dr, dc = self.memory.pop()
            nr, nc = r + dr, c + dc
            if self._visited(nr, nc):
                continue
            self._connect(r, c, dr, dc)
            self._add_frontier(nr, nc)

        return self.wall_status.astype(np.uint8)
