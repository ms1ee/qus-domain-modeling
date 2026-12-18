"""Prim's algorithm maze generation based on a wall-status vector."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import OPEN, WALL

Cell = Tuple[int, int]


class PrimGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    Attributes:
        wall_status_vector: list with one entry per cell of depth 5:
            [visited_flag, top_wall, bottom_wall, left_wall, right_wall],
            where a wall status of 1 means the wall is still present.
        visit_flags: boolean matrix (rows, cols) of visited cells.
        memory: list of carved passages ((row, col), (neighbour_row, neighbour_col)).
    """

    DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self.wall_status_vector: List[List[int]] = []
        self.visit_flags: Optional[np.ndarray] = None
        self.memory: List[Tuple[Cell, Cell]] = []

    def generate(self, rows: int, cols: int, start_cell: Cell = (0, 0)) -> np.ndarray:
        """Carve a maze over a rows x cols cell grid, seeded at start_cell."""
        self.wall_status_vector = [[0, 1, 1, 1, 1] for _ in range(rows * cols)]
        self.visit_flags = np.zeros((rows, cols), dtype=bool)
        self.memory = []
        frontier: List[Tuple[int, int, int]] = []

        def visit(row: int, col: int) -> None:
            self.visit_flags[row, col] = True
            self.wall_status_vector[row * cols + col][0] = 1
            for k, (d_row, d_col) in enumerate(self.DIRECTIONS):
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and not self.visit_flags[n_row, n_col]:
                    frontier.append((row, col, k))

        visit(start_cell[0], start_cell[1])
        while frontier:
            idx = self._rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            row, col, k = frontier.pop()
            d_row, d_col = self.DIRECTIONS[k]
            n_row, n_col = row + d_row, col + d_col
            if self.visit_flags[n_row, n_col]:
                continue
            self.wall_status_vector[row * cols + col][1 + k] = 0
            self.wall_status_vector[n_row * cols + n_col][1 + (k ^ 1)] = 0
            self.memory.append(((row, col), (n_row, n_col)))
            visit(n_row, n_col)

        return self._to_maze_map(rows, cols)

    def _to_maze_map(self, rows: int, cols: int) -> np.ndarray:
        """Convert the wall status vector into the standard 0/1 maze matrix."""
        maze_map = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
        for row in range(rows):
            for col in range(cols):
                entry = self.wall_status_vector[row * cols + col]
                maze_map[2 * row + 1, 2 * col + 1] = OPEN
                for k, (d_row, d_col) in enumerate(self.DIRECTIONS):
                    if entry[1 + k] == 0:
                        maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = OPEN
        return maze_map
