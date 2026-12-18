"""Prim-style randomized maze generation on a wall-status matrix."""

from __future__ import annotations

import random
from typing import List, Optional, Sequence, Tuple

import numpy as np

from algorithms.grid_utils import DIRECTIONS, PATH_VALUE, WALL_VALUE

# Wall-status layout: index 0 = visited flag, 1..4 = walls in DIRECTIONS order
# (1 = north, 2 = south, 3 = west, 4 = east). A value of 1 means the wall exists.
VISITED_INDEX = 0


class PrimGenerator:
    """Generates a perfect maze with a randomized Prim algorithm.

    The wall-status matrix has shape (cell_rows, cell_cols, 5). The cell at
    (i, j) occupies matrix position (2i + 1, 2j + 1); walls between cells sit
    at the positions between them, which yields a standard maze matrix.

    Attributes:
        wall_status_matrix: uint8 array of visit flags and wall statuses.
        memory: list of (cell_row, cell_col, direction) frontier walls.
    """

    def __init__(self) -> None:
        self.wall_status_matrix: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int, int]] = []

    def generate(self, shape: Sequence[int], start_point: Sequence[int],
                 rng: Optional[random.Random] = None) -> np.ndarray:
        """Generate a maze matrix of the given shape, growing from start_point.

        start_point must be a lattice cell (odd row and column).
        """
        rows, cols = int(shape[0]), int(shape[1])
        cell_rows, cell_cols = rows // 2, cols // 2
        rng = rng if rng is not None else random.Random()

        wsm = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
        wsm[:, :, 1:] = 1
        self.wall_status_matrix = wsm

        si = (int(start_point[0]) - 1) // 2
        sj = (int(start_point[1]) - 1) // 2
        wsm[si, sj, VISITED_INDEX] = 1
        self.memory = [(si, sj, d) for d in range(4)]

        while self.memory:
            idx = rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            ci, cj, d = self.memory.pop()
            dr, dc = DIRECTIONS[d]
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and wsm[ni, nj, VISITED_INDEX] == 0:
                wsm[ci, cj, 1 + d] = 0
                wsm[ni, nj, 1 + (d ^ 1)] = 0
                wsm[ni, nj, VISITED_INDEX] = 1
                for nd in range(4):
                    self.memory.append((ni, nj, nd))

        return self._to_maze_matrix(wsm, rows, cols)

    @staticmethod
    def _to_maze_matrix(wsm: np.ndarray, rows: int, cols: int) -> np.ndarray:
        """Convert the wall-status matrix into a standard 0/1 maze matrix."""
        cell_rows, cell_cols = wsm.shape[0], wsm.shape[1]
        maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
        east_index = 1 + 3
        south_index = 1 + 1
        for i in range(cell_rows):
            for j in range(cell_cols):
                maze[2 * i + 1, 2 * j + 1] = PATH_VALUE
                if j + 1 < cell_cols and wsm[i, j, east_index] == 0:
                    maze[2 * i + 1, 2 * j + 2] = PATH_VALUE
                if i + 1 < cell_rows and wsm[i, j, south_index] == 0:
                    maze[2 * i + 2, 2 * j + 1] = PATH_VALUE
        return maze
