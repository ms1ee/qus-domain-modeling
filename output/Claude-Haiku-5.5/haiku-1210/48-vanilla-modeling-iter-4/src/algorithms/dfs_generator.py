"""Depth-first search (recursive backtracker) maze generation."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS
from config import WALL_VALUE, PATH_VALUE


class DFSMazeGenerator:
    """Generate a perfect maze (acyclic and connected) with iterative DFS.

    Attributes:
        maze_map: uint8 matrix of the maze (1 = wall, 0 = path).
        maze_state: uint8 matrix of cell visit status (1 = visited).
        memory: stack of cell indices recording the DFS state.
    """

    algorithm_name = "dfs"

    def __init__(
        self,
        rows: int,
        cols: int,
        start_point: List[int],
        seed: Optional[int] = None,
    ) -> None:
        """Prepare the generator.

        Args:
            rows: Maze row count (>= 3).
            cols: Maze column count (>= 3).
            start_point: Grid start [row, col] with odd coordinates.
            seed: Optional random seed for reproducibility.
        """
        self.rows = rows
        self.cols = cols
        self.cell_rows = (rows - 1) // 2
        self.cell_cols = (cols - 1) // 2
        self.start_point = list(start_point)
        self.rng = random.Random(seed)
        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((self.cell_rows, self.cell_cols), dtype=np.uint8)
        self.memory: List[Tuple[int, int]] = []

    def generate(self) -> np.ndarray:
        """Carve the maze and return the uint8 maze matrix."""
        start_row, start_col = self.start_point
        s_cell = ((start_row - 1) // 2, (start_col - 1) // 2)
        self.maze_state[s_cell] = 1
        self.maze_map[2 * s_cell[0] + 1, 2 * s_cell[1] + 1] = PATH_VALUE
        self.memory = [s_cell]

        while self.memory:
            c_row, c_col = self.memory[-1]
            options: List[Tuple[int, int, int, int]] = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = c_row + d_row, c_col + d_col
                if (
                    0 <= n_row < self.cell_rows
                    and 0 <= n_col < self.cell_cols
                    and self.maze_state[n_row, n_col] == 0
                ):
                    options.append((n_row, n_col, d_row, d_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col, d_row, d_col = self.rng.choice(options)
            self.maze_state[n_row, n_col] = 1
            self.maze_map[2 * c_row + 1 + d_row, 2 * c_col + 1 + d_col] = PATH_VALUE
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = PATH_VALUE
            self.memory.append((n_row, n_col))

        return self.maze_map
