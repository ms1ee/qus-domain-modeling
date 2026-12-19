"""Prim's algorithm maze generator."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from .common import DIRECTIONS


class PrimGenerator:
    """Generate a perfect maze with randomized Prim's algorithm.

    Each cell is described by a vector of depth 5:
        index 0: visited flag
        index 1: wall to the up neighbour
        index 2: wall to the down neighbour
        index 3: wall to the left neighbour
        index 4: wall to the right neighbour
    """

    name = "prim"
    DEPTH = 5
    VISITED = 0
    WALL_UP = 1
    WALL_DOWN = 2
    WALL_LEFT = 3
    WALL_RIGHT = 4

    # direction -> (wall channel of current cell, wall channel of neighbour)
    _WALL_CHANNELS = {
        (-1, 0): (1, 2),
        (1, 0): (2, 1),
        (0, -1): (3, 4),
        (0, 1): (4, 3),
    }

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self._rng = rng if rng is not None else random.Random()

    def generate(
        self, cell_rows: int, cell_cols: int, start_cell: Tuple[int, int]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Generate a maze.

        Returns:
            (maze_matrix, vector) where ``maze_matrix`` is the uint8 maze of
            shape (2*cell_rows+1, 2*cell_cols+1) and ``vector`` is the boolean
            per-cell vector of shape (cell_rows, cell_cols, 5).
        """
        vector = np.zeros((cell_rows, cell_cols, self.DEPTH), dtype=bool)
        vector[:, :, self.WALL_UP:] = True  # all walls initially present

        sr, sc = start_cell
        vector[sr, sc, self.VISITED] = True
        memory: List[Tuple[int, int, int, int]] = []  # frontier edges
        self._add_frontier(vector, sr, sc, memory)

        while memory:
            idx = self._rng.randrange(len(memory))
            memory[idx], memory[-1] = memory[-1], memory[idx]
            r, c, dr, dc = memory.pop()
            nr, nc = r + dr, c + dc
            if vector[nr, nc, self.VISITED]:
                continue
            cur_channel, nb_channel = self._WALL_CHANNELS[(dr, dc)]
            vector[r, c, cur_channel] = False
            vector[nr, nc, nb_channel] = False
            vector[nr, nc, self.VISITED] = True
            self._add_frontier(vector, nr, nc, memory)

        return self._vector_to_matrix(vector), vector

    def _add_frontier(
        self, vector: np.ndarray, r: int, c: int, memory: List[Tuple[int, int, int, int]]
    ) -> None:
        """Push edges from cell (r, c) to unvisited neighbours."""
        rows, cols = vector.shape[0], vector.shape[1]
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not vector[nr, nc, self.VISITED]:
                memory.append((r, c, dr, dc))

    def _vector_to_matrix(self, vector: np.ndarray) -> np.ndarray:
        """Convert the wall-status vector into the standard maze matrix."""
        rows, cols = vector.shape[0], vector.shape[1]
        matrix = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
        matrix[1::2, 1::2] = 0  # cells are always open
        matrix[1::2, 2::2] = (~vector[:, :, self.WALL_RIGHT]).astype(np.uint8)
        matrix[2::2, 1::2] = (~vector[:, :, self.WALL_DOWN]).astype(np.uint8)
        return matrix
