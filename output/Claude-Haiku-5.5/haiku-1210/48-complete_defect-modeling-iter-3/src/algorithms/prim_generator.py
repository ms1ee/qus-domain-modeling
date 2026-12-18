"""Prim-style maze generation.

A vector (flattened maze) stores wall statuses, a flag vector stores cell
visit status, and `memory` holds the frontier walls (walls between visited
and unvisited cells). A random frontier wall is opened whenever it leads to an
unvisited cell, which guarantees a connected (perfect) maze.
"""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import CELL_OFFSETS
from config import PATH_VALUE, WALL_VALUE


class PrimGenerator:
    """Generate perfect mazes with a randomized Prim algorithm.

    Attributes:
        vector: Flattened maze (uint8), 1 = wall, 0 = path.
        visit_flags: Flattened boolean vector, True when a cell has been visited.
        wall_statuses: List of wall coordinates (row, col) that were opened.
        memory: Frontier walls as (wall_row, wall_col, cell_row, cell_col).
    """

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.vector: Optional[np.ndarray] = None
        self.visit_flags: Optional[np.ndarray] = None
        self.wall_statuses: List[Tuple[int, int]] = []
        self.memory: List[Tuple[int, int, int, int]] = []

    def generate(self, rows: int, cols: int, start_point=(0, 0)) -> np.ndarray:
        """Generate a maze of shape (rows, cols) starting from start_point.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
        """
        total = rows * cols
        self.vector = np.full(total, WALL_VALUE, dtype=np.uint8)
        self.visit_flags = np.zeros(total, dtype=bool)
        self.wall_statuses = []
        self.memory = []

        sr, sc = int(start_point[0]), int(start_point[1])
        self._visit(sr, sc, rows, cols)

        while self.memory:
            pos = self.rng.randrange(len(self.memory))
            self.memory[pos], self.memory[-1] = self.memory[-1], self.memory[pos]
            wall_r, wall_c, cell_r, cell_c = self.memory.pop()

            if self.visit_flags[cell_r * cols + cell_c]:
                continue

            self.vector[wall_r * cols + wall_c] = PATH_VALUE
            self.wall_statuses.append((wall_r, wall_c))
            self._visit(cell_r, cell_c, rows, cols)

        return self.vector.reshape(rows, cols).copy()

    def _visit(self, row: int, col: int, rows: int, cols: int) -> None:
        """Mark a cell as visited and add its frontier walls to memory."""
        self.visit_flags[row * cols + col] = True
        self.vector[row * cols + col] = PATH_VALUE
        for dr, dc in CELL_OFFSETS:
            nr, nc = row + dr, col + dc
            if 0 <= nr < rows and 0 <= nc < cols and not self.visit_flags[nr * cols + nc]:
                wall_r = (row + nr) // 2
                wall_c = (col + nc) // 2
                self.memory.append((wall_r, wall_c, nr, nc))
