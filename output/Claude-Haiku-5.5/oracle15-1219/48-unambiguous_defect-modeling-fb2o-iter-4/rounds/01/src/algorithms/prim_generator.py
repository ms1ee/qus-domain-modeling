"""Prim's algorithm based maze generation."""
from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

from .common import last_cell_index

# Cell vector layout (depth 5 per cell):
#   [visited, wall_up, wall_down, wall_left, wall_right]
# A wall flag of 1 means the wall in that direction is still present.
CELL_FIELDS = 5
VISITED = 0
WALL_UP = 1
WALL_DOWN = 2
WALL_LEFT = 3
WALL_RIGHT = 4

# (row step, column step, wall flag on source cell, wall flag on target cell)
_CELL_DIRECTIONS = (
    (-1, 0, WALL_UP, WALL_DOWN),
    (1, 0, WALL_DOWN, WALL_UP),
    (0, -1, WALL_LEFT, WALL_RIGHT),
    (0, 1, WALL_RIGHT, WALL_LEFT),
)


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm.

    Attributes:
        cell_vector: uint8 array of shape (cell_rows, cell_cols, 5) holding
            visit flags and wall statuses for each cell.
        wall_status: uint8 maze matrix (1 = wall, 0 = passage) converted from
            the cell vector.
        memory: list of events ("visit", cell) / ("carve", from, to).
    """

    def __init__(self, rng: Optional[np.random.Generator] = None) -> None:
        self.rng = rng if rng is not None else np.random.default_rng()
        self.cell_vector: Optional[np.ndarray] = None
        self.wall_status: Optional[np.ndarray] = None
        self.memory: List[tuple] = []

    def generate(self, rows: int, cols: int, start_point: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of shape (rows, cols) that starts growing at start_point."""
        sr, sc = start_point
        if sr % 2 == 0 or sc % 2 == 0:
            raise ValueError("Prim start point must be on a cell position (odd row and column)")
        last_r = last_cell_index(rows)
        last_c = last_cell_index(cols)
        cell_rows = (last_r + 1) // 2
        cell_cols = (last_c + 1) // 2

        self.cell_vector = np.zeros((cell_rows, cell_cols, CELL_FIELDS), dtype=np.uint8)
        self.cell_vector[:, :, WALL_UP:WALL_RIGHT + 1] = 1
        self.memory = []

        frontier: List[tuple] = []
        self._mark_visited((sr - 1) // 2, (sc - 1) // 2, frontier)

        while frontier:
            idx = int(self.rng.integers(len(frontier)))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            fi, fj, ti, tj, from_flag, to_flag = frontier.pop()
            if self.cell_vector[ti, tj, VISITED]:
                continue
            self.cell_vector[fi, fj, from_flag] = 0
            self.cell_vector[ti, tj, to_flag] = 0
            self.memory.append(("carve", (fi, fj), (ti, tj)))
            self._mark_visited(ti, tj, frontier)

        self.wall_status = self._cells_to_matrix(rows, cols)
        return self.wall_status.copy()

    def _mark_visited(self, i: int, j: int, frontier: List[tuple]) -> None:
        """Mark a cell visited and add its unvisited neighbours to the frontier."""
        self.cell_vector[i, j, VISITED] = 1
        self.memory.append(("visit", (i, j)))
        cell_rows, cell_cols = self.cell_vector.shape[0], self.cell_vector.shape[1]
        for dr, dc, flag_from, flag_to in _CELL_DIRECTIONS:
            ni, nj = i + dr, j + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not self.cell_vector[ni, nj, VISITED]:
                frontier.append((i, j, ni, nj, flag_from, flag_to))

    def _cells_to_matrix(self, rows: int, cols: int) -> np.ndarray:
        """Convert the cell vector into the standard wall/passage maze matrix."""
        matrix = np.ones((rows, cols), dtype=np.uint8)
        cell_rows, cell_cols = self.cell_vector.shape[0], self.cell_vector.shape[1]
        for i in range(cell_rows):
            for j in range(cell_cols):
                r, c = 2 * i + 1, 2 * j + 1
                if self.cell_vector[i, j, VISITED]:
                    matrix[r, c] = 0
                if self.cell_vector[i, j, WALL_RIGHT] == 0:
                    matrix[r, c + 1] = 0
                if self.cell_vector[i, j, WALL_DOWN] == 0:
                    matrix[r + 1, c] = 0
        return matrix
