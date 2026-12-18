"""Prim's algorithm based maze generation."""

import random
from typing import List, Tuple

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates perfect mazes with a randomized Prim's algorithm.

    Attributes:
        visit_flags: flat list of visit flags, one per cell (row-major).
        wall_status: list of opened wall positions (matrix coordinates).
        memory: frontier list of candidate walls
                (wall_row, wall_col, target_cell_row, target_cell_col).
    """

    def __init__(self):
        self.visit_flags: List[bool] = []
        self.wall_status: List[Tuple[int, int]] = []
        self.memory: List[Tuple[int, int, int, int]] = []

    def generate(
        self,
        cell_rows: int,
        cell_cols: int,
        start_cell: Tuple[int, int],
        rng: random.Random,
    ) -> np.ndarray:
        """Carve a maze over a cell grid and return the uint8 maze matrix."""
        rows = 2 * cell_rows + 1
        cols = 2 * cell_cols + 1
        maze = np.ones((rows, cols), dtype=np.uint8)
        self.visit_flags = [False] * (cell_rows * cell_cols)
        self.wall_status = []
        self.memory = []

        def index(r_pos: int, c_pos: int) -> int:
            return r_pos * cell_cols + c_pos

        def add_frontier(c_row: int, c_col: int) -> None:
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = c_row + d_row, c_col + d_col
                if (
                    0 <= n_row < cell_rows
                    and 0 <= n_col < cell_cols
                    and not self.visit_flags[index(n_row, n_col)]
                ):
                    wall_row = 2 * c_row + 1 + d_row
                    wall_col = 2 * c_col + 1 + d_col
                    self.memory.append((wall_row, wall_col, n_row, n_col))

        s_row, s_col = start_cell
        self.visit_flags[index(s_row, s_col)] = True
        maze[2 * s_row + 1, 2 * s_col + 1] = 0
        add_frontier(s_row, s_col)

        while self.memory:
            pick = rng.randrange(len(self.memory))
            self.memory[pick], self.memory[-1] = self.memory[-1], self.memory[pick]
            wall_row, wall_col, n_row, n_col = self.memory.pop()
            if self.visit_flags[index(n_row, n_col)]:
                continue
            self.visit_flags[index(n_row, n_col)] = True
            maze[wall_row, wall_col] = 0
            maze[2 * n_row + 1, 2 * n_col + 1] = 0
            self.wall_status.append((wall_row, wall_col))
            add_frontier(n_row, n_col)

        return maze.copy()
