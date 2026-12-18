"""Prim's algorithm maze generator."""

from __future__ import annotations

import time
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import (
    GenerationResult,
    generation_end_cell,
    resolve_generation_start,
    validate_size,
)
from config import CELL_STEP, OPEN_VALUE, WALL_VALUE

# Frontier wall record: (wall_row, wall_col, target_row, target_col)
FrontierWall = Tuple[int, int, int, int]


class PrimGenerator:
    """Generate perfect mazes using randomised Prim's algorithm.

    Attributes:
        vector: list of all cell coordinates in the grid.
        visit_flags: boolean matrix of visited cells.
        wall_status: uint8 matrix of walls (1) and openings (0).
        memory: frontier list of candidate walls that may be opened.
    """

    algorithm_name = "prim"

    def __init__(self, rng: Optional[np.random.Generator] = None):
        self.rng = rng if rng is not None else np.random.default_rng()
        self.vector: List[Tuple[int, int]] = []
        self.visit_flags: Optional[np.ndarray] = None
        self.wall_status: Optional[np.ndarray] = None
        self.memory: List[FrontierWall] = []

    def generate(self, size, start_point=None) -> GenerationResult:
        """Generate a maze of the given (rows, cols) size.

        Raises:
            ValueError / TypeError for invalid size or start point.
        """
        rows, cols = validate_size(size)
        start = resolve_generation_start(start_point, rows, cols)
        began = time.perf_counter()

        self.visit_flags = np.zeros((rows, cols), dtype=bool)
        self.wall_status = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.vector = [
            (r, c) for r in range(0, rows, CELL_STEP) for c in range(0, cols, CELL_STEP)
        ]
        self.memory = []

        self._open_cell(start, rows, cols)
        while self.memory:
            idx = int(self.rng.integers(len(self.memory)))
            item = self.memory[idx]
            last = self.memory.pop()
            if idx < len(self.memory):
                self.memory[idx] = last
            wall_r, wall_c, tr, tc = item
            if self.visit_flags[tr, tc]:
                continue
            self.wall_status[wall_r, wall_c] = OPEN_VALUE
            self._open_cell((tr, tc), rows, cols)

        elapsed = time.perf_counter() - began
        end = generation_end_cell(rows, cols)
        return GenerationResult(
            maze_matrix=self.wall_status.copy(),
            generation_time=elapsed,
            start_point=[int(start[0]), int(start[1])],
            end_point=[int(end[0]), int(end[1])],
        )

    def _open_cell(self, cell: Tuple[int, int], rows: int, cols: int) -> None:
        """Mark a cell as visited and add its unvisited neighbour walls to memory."""
        r, c = cell
        self.visit_flags[r, c] = True
        self.wall_status[r, c] = OPEN_VALUE
        for dr, dc in ((-CELL_STEP, 0), (CELL_STEP, 0), (0, -CELL_STEP), (0, CELL_STEP)):
            tr, tc = r + dr, c + dc
            if 0 <= tr < rows and 0 <= tc < cols and not self.visit_flags[tr, tc]:
                self.memory.append((r + dr // CELL_STEP, c + dc // CELL_STEP, tr, tc))
