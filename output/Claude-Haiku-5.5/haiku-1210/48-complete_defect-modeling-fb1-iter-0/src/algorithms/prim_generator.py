"""Prim's algorithm maze generator."""

from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from algorithms._common import DIRECTIONS


class PrimGenerator:
    """Carves a perfect maze by repeatedly opening frontier walls.

    Attributes:
        memory: Frontier walls as (cell_row, cell_col, dr, dc) tuples.
        opened_walls: Matrix coordinates of walls that were opened.
        wall_status: Maze matrix (1 wall, 0 open).
        visit_flags: Cell visit flags (1 visited, 0 unvisited).
    """

    name = "prim"

    def __init__(self) -> None:
        self.memory: List[Tuple[int, int, int, int]] = []
        self.opened_walls: List[Tuple[int, int]] = []
        self.wall_status: np.ndarray = np.zeros((0, 0), dtype=np.uint8)
        self.visit_flags: np.ndarray = np.zeros((0, 0), dtype=np.uint8)

    def generate(self, cell_rows: int, cell_cols: int, start_cell: Tuple[int, int], rng: random.Random) -> np.ndarray:
        """Generate a maze matrix of shape (2*cell_rows+1, 2*cell_cols+1)."""
        height, width = 2 * cell_rows + 1, 2 * cell_cols + 1
        self.wall_status = np.ones((height, width), dtype=np.uint8)
        self.visit_flags = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.memory = []
        self.opened_walls = []

        def visit(r: int, c: int) -> None:
            self.visit_flags[r, c] = 1
            self.wall_status[2 * r + 1, 2 * c + 1] = 0
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and self.visit_flags[nr, nc] == 0:
                    self.memory.append((r, c, dr, dc))

        sr, sc = start_cell
        visit(sr, sc)
        while self.memory:
            idx = rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            r, c, dr, dc = self.memory.pop()
            nr, nc = r + dr, c + dc
            if self.visit_flags[nr, nc] != 0:
                continue
            wall_r, wall_c = 2 * r + 1 + dr, 2 * c + 1 + dc
            self.wall_status[wall_r, wall_c] = 0
            self.opened_walls.append((wall_r, wall_c))
            visit(nr, nc)
        return self.wall_status.copy()
