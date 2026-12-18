"""Prim's algorithm maze generation."""

from __future__ import annotations

import numpy as np

from algorithms.base import DIRECTIONS, BaseGenerator


class PrimGenerator(BaseGenerator):
    """Generate mazes with randomized Prim's algorithm.

    Attributes:
        wall_status_matrix: uint8 matrix of wall statuses (1 wall, 0 open).
        visit_flags: bool matrix of visited cells.
        memory: candidate walls (wall_r, wall_c, target_r, target_c) on the frontier.
        opened_walls: list of walls that were opened, in order.
    """

    algorithm_name = "prim"

    def __init__(self, rng=None):
        super().__init__(rng)
        self.wall_status_matrix = None
        self.visit_flags = None
        self.memory = []
        self.opened_walls = []

    def _visit(self, rows, cols, r, c):
        self.visit_flags[r, c] = True
        self.wall_status_matrix[r, c] = 0
        for dr, dc in DIRECTIONS:
            wr, wc = r + dr, c + dc
            tr, tc = r + 2 * dr, c + 2 * dc
            if 0 <= tr < rows and 0 <= tc < cols and not self.visit_flags[tr, tc]:
                self.memory.append((wr, wc, tr, tc))

    def _carve(self, rows, cols, start) -> np.ndarray:
        self.wall_status_matrix = np.ones((rows, cols), dtype=np.uint8)
        self.visit_flags = np.zeros((rows, cols), dtype=bool)
        self.memory = []
        self.opened_walls = []
        self._visit(rows, cols, start[0], start[1])

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            wr, wc, tr, tc = self.memory.pop()
            if self.visit_flags[tr, tc]:
                continue
            self.wall_status_matrix[wr, wc] = 0
            self.opened_walls.append((wr, wc))
            self._visit(rows, cols, tr, tc)
        return self.wall_status_matrix.copy()
