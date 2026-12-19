"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random

import numpy as np

from .common import DIRECTIONS, prepare_lattice

PARITY = 0


class DFSGenerator:
    """Generates a perfect (acyclic, connected) maze using an explicit DFS stack.

    Cells live on the even-index lattice; walls between cells are carved
    as passages. maze_map: uint8 matrix (1 = wall, 0 = path).
    maze_state: per-cell visit status (0 = unvisited, 1 = visited).
    memory: DFS stack of cell indices.
    """

    def __init__(self, size, start_point=(0, 0), seed=None) -> None:
        (
            self.rows,
            self.cols,
            start,
            end,
            self.cell_rows,
            self.cell_cols,
        ) = prepare_lattice(size, start_point, PARITY)
        self.start_point = [int(start[0]), int(start[1])]
        self.end_point = [int(end[0]), int(end[1])]
        self.memory: list = []
        self.maze_map: np.ndarray | None = None
        self.maze_state: np.ndarray | None = None
        self._rng = random.Random(seed)

    def _carve(self, ci: int, cj: int, ni: int, nj: int) -> None:
        pr, pc = PARITY + 2 * ci, PARITY + 2 * cj
        qr, qc = PARITY + 2 * ni, PARITY + 2 * nj
        self.maze_map[(pr + qr) // 2, (pc + qc) // 2] = 0
        self.maze_map[qr, qc] = 0

    def generate(self) -> np.ndarray:
        """Generate and return the maze matrix (uint8, 0 = path, 1 = wall)."""
        self.maze_map = np.ones((self.rows, self.cols), dtype=np.uint8)
        self.maze_state = np.zeros((self.cell_rows, self.cell_cols), dtype=np.uint8)

        si = (self.start_point[0] - PARITY) // 2
        sj = (self.start_point[1] - PARITY) // 2
        self.maze_state[si, sj] = 1
        self.maze_map[self.start_point[0], self.start_point[1]] = 0
        self.memory = [(si, sj)]

        while self.memory:
            ci, cj = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                ni, nj = ci + dr, cj + dc
                if (
                    0 <= ni < self.cell_rows
                    and 0 <= nj < self.cell_cols
                    and self.maze_state[ni, nj] == 0
                ):
                    options.append((ni, nj))
            if not options:
                self.memory.pop()
                continue
            ni, nj = self._rng.choice(options)
            self._carve(ci, cj, ni, nj)
            self.maze_state[ni, nj] = 1
            self.memory.append((ni, nj))

        return self.maze_map.copy()
