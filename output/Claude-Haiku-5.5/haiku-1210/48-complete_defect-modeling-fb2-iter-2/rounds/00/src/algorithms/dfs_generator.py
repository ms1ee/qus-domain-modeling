"""Depth-first (recursive backtracker) maze generation."""

import random
from typing import List, Tuple

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect mazes by randomized depth-first search.

    Attributes:
        maze_map: matrix of the maze (1 = wall, 0 = open).
        maze_state: visit status per cell of the cell grid.
        memory: stack of cell states used for backtracking.
    """

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory: List[Tuple[int, int]] = []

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
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)

        s_row, s_col = start_cell
        self.maze_state[s_row, s_col] = True
        self.maze_map[2 * s_row + 1, 2 * s_col + 1] = 0
        self.memory = [(s_row, s_col)]

        while self.memory:
            c_row, c_col = self.memory[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = c_row + d_row, c_col + d_col
                if (
                    0 <= n_row < cell_rows
                    and 0 <= n_col < cell_cols
                    and not self.maze_state[n_row, n_col]
                ):
                    candidates.append((n_row, n_col, d_row, d_col))
            if not candidates:
                self.memory.pop()
                continue
            n_row, n_col, d_row, d_col = rng.choice(candidates)
            # Open the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * c_row + 1 + d_row, 2 * c_col + 1 + d_col] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = True
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
