"""Maze generation with Prim's randomized minimum-spanning-tree method.

Cells lie at even matrix indices and walls between cells at odd indices.
The frontier of candidate walls is kept in ``memory``; a random frontier
wall is opened each step, which guarantees a connected perfect maze.
"""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import check_cell_grid

CELL_OFFSETS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates perfect mazes using randomized Prim's algorithm."""

    def __init__(self) -> None:
        self.wall_status: Optional[np.ndarray] = None
        self.visit_flags: Optional[np.ndarray] = None
        # Each entry: (wall_row, wall_col, cell_row, cell_col)
        self.memory: List[Tuple[int, int, int, int]] = []

    def generate(
        self,
        rows: int,
        cols: int,
        start_cell: Tuple[int, int] = (0, 0),
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """Generate a maze of shape (rows, cols).

        Returns:
            uint8 matrix with 0 for open passages and 1 for walls.
        """
        check_cell_grid(rows, cols, start_cell)
        rng = random.Random(seed)
        cell_rows = (rows + 1) // 2
        cell_cols = (cols + 1) // 2
        sr, sc = int(start_cell[0]), int(start_cell[1])

        self.wall_status = np.ones((rows, cols), dtype=np.uint8)
        self.visit_flags = np.zeros((cell_rows, cell_cols), dtype=bool)
        self.memory = []
        self._visit(sr, sc, cell_rows, cell_cols)

        while self.memory:
            idx = rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            wall_r, wall_c, cell_r, cell_c = self.memory.pop()
            if self.visit_flags[cell_r, cell_c]:
                continue
            self.wall_status[wall_r, wall_c] = 0
            self._visit(cell_r, cell_c, cell_rows, cell_cols)

        return self.wall_status

    def _visit(self, r: int, c: int, cell_rows: int, cell_cols: int) -> None:
        """Mark a cell visited and add its unvisited neighbour walls to memory."""
        self.visit_flags[r, c] = True
        self.wall_status[2 * r, 2 * c] = 0
        for dr, dc in CELL_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not self.visit_flags[nr, nc]:
                self.memory.append((2 * r + dr, 2 * c + dc, nr, nc))
