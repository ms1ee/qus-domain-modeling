"""Prim's algorithm maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Sequence, Tuple

import numpy as np

from algorithms.common import anchor_for_point

# Depth of the per-cell status vector: [visited, wall_north, wall_east, wall_south, wall_west]
PRIM_DEPTH = 5
VISITED, NORTH, EAST, SOUTH, WEST = 0, 1, 2, 3, 4

# (d_row, d_col, wall channel of current cell, wall channel of neighbour)
DIRECTION_CHANNELS = (
    (-1, 0, NORTH, SOUTH),
    (0, 1, EAST, WEST),
    (1, 0, SOUTH, NORTH),
    (0, -1, WEST, EAST),
)


class PrimGenerator:
    """Generates a perfect maze using Prim's randomized algorithm.

    Attributes:
        wall_status: array of shape (cell_rows, cell_cols, 5) holding the
            visit flag and the four wall flags of each cell.
        memory: frontier list of candidate edges ``(row, col, direction)``.
    """

    def __init__(self) -> None:
        self.wall_status: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int, int]] = []

    def _push_edges(self, info: np.ndarray, i: int, j: int) -> None:
        n_rows, n_cols = info.shape[0], info.shape[1]
        for d, (d_i, d_j, _, _) in enumerate(DIRECTION_CHANNELS):
            ni, nj = i + d_i, j + d_j
            if 0 <= ni < n_rows and 0 <= nj < n_cols and not info[ni, nj, VISITED]:
                self.memory.append((i, j, d))

    def generate(self, rows: int, cols: int, start_point: Sequence[int],
                 rng: Optional[random.Random] = None) -> np.ndarray:
        """Carve a maze of shape ``(rows, cols)`` with Prim's algorithm."""
        rng = rng or random.Random()
        n_rows, n_cols = (rows - 1) // 2, (cols - 1) // 2
        info = np.zeros((n_rows, n_cols, PRIM_DEPTH), dtype=np.uint8)
        info[:, :, NORTH:WEST + 1] = 1  # every wall starts closed

        anchor_row, anchor_col = anchor_for_point(int(start_point[0]), int(start_point[1]))
        si, sj = (anchor_row - 1) // 2, (anchor_col - 1) // 2
        info[si, sj, VISITED] = 1
        self.memory = []
        self._push_edges(info, si, sj)

        while self.memory:
            idx = rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            ci, cj, d = self.memory.pop()
            d_i, d_j, here, there = DIRECTION_CHANNELS[d]
            ni, nj = ci + d_i, cj + d_j
            if info[ni, nj, VISITED]:
                continue
            info[ci, cj, here] = 0
            info[ni, nj, there] = 0
            info[ni, nj, VISITED] = 1
            self._push_edges(info, ni, nj)

        self.wall_status = info

        # convert the wall-status matrix into a standard 0/1 maze
        maze = np.ones((rows, cols), dtype=np.uint8)
        for i in range(n_rows):
            for j in range(n_cols):
                if not info[i, j, VISITED]:
                    continue
                maze[2 * i + 1, 2 * j + 1] = 0
                if info[i, j, EAST] == 0:
                    maze[2 * i + 1, 2 * j + 2] = 0
                if info[i, j, SOUTH] == 0:
                    maze[2 * i + 2, 2 * j + 1] = 0
        return maze
