"""Prim's algorithm maze generation."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS
from config import WALL_VALUE, PATH_VALUE

# Depth of the per-cell vector: [visited, wall_up, wall_down, wall_left, wall_right].
CELL_VECTOR_DEPTH = 5
VISITED_INDEX = 0


class PrimMazeGenerator:
    """Generate a perfect maze with randomized Prim's algorithm.

    Attributes:
        cell_state: array of shape (cell_rows, cell_cols, 5) holding the
            visit flag at index 0 and wall status (1 = closed) at indices 1..4
            for the up, down, left and right walls.
        memory: list of frontier walls (row, col, direction_index).
        maze_map: uint8 maze matrix (1 = wall, 0 = path).
    """

    algorithm_name = "prim"

    def __init__(
        self,
        rows: int,
        cols: int,
        start_point: List[int],
        seed: Optional[int] = None,
    ) -> None:
        self.rows = rows
        self.cols = cols
        self.cell_rows = (rows - 1) // 2
        self.cell_cols = (cols - 1) // 2
        self.start_point = list(start_point)
        self.rng = random.Random(seed)
        self.cell_state = np.ones(
            (self.cell_rows, self.cell_cols, CELL_VECTOR_DEPTH), dtype=np.uint8
        )
        self.cell_state[:, :, VISITED_INDEX] = 0
        self.memory: List[Tuple[int, int, int]] = []
        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)

    def _add_frontier(self, c_row: int, c_col: int) -> None:
        """Record all in-bounds walls of a cell as frontier walls."""
        for d_index, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = c_row + d_row, c_col + d_col
            if 0 <= n_row < self.cell_rows and 0 <= n_col < self.cell_cols:
                self.memory.append((c_row, c_col, d_index))

    def generate(self) -> np.ndarray:
        """Carve the maze and return the uint8 maze matrix."""
        start_row, start_col = self.start_point
        s_row = (start_row - 1) // 2
        s_col = (start_col - 1) // 2
        self.cell_state[s_row, s_col, VISITED_INDEX] = 1
        self._add_frontier(s_row, s_col)

        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            c_row, c_col, d_index = self.memory.pop()
            d_row, d_col = DIRECTIONS[d_index]
            n_row, n_col = c_row + d_row, c_col + d_col
            if self.cell_state[n_row, n_col, VISITED_INDEX]:
                continue
            self.cell_state[c_row, c_col, 1 + d_index] = 0
            self.cell_state[n_row, n_col, 1 + (d_index ^ 1)] = 0
            self.cell_state[n_row, n_col, VISITED_INDEX] = 1
            self._add_frontier(n_row, n_col)

        # Convert the wall status matrix into the standard maze format.
        for c_row in range(self.cell_rows):
            for c_col in range(self.cell_cols):
                self.maze_map[2 * c_row + 1, 2 * c_col + 1] = PATH_VALUE
                for d_index, (d_row, d_col) in enumerate(DIRECTIONS):
                    if self.cell_state[c_row, c_col, 1 + d_index] == 0:
                        self.maze_map[
                            2 * c_row + 1 + d_row, 2 * c_col + 1 + d_col
                        ] = PATH_VALUE

        return self.maze_map
