"""Depth-first search (recursive backtracker) maze generation."""

import random
from typing import List, Optional, Tuple

import numpy as np

from .common import OPEN_VALUE, WALL_VALUE

CELL_DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect mazes with an explicit DFS stack (``memory``).

    Cells live at even matrix indices; odd indices hold passages or walls
    between cells.
    """

    name = "dfs"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []

    def generate(self, rows: int, cols: int, start_cell: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of shape (rows, cols) starting from ``start_cell``.

        ``rows`` and ``cols`` must be odd and at least 3, and ``start_cell``
        must be an even-indexed cell position inside the matrix.
        """
        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        start_row, start_col = start_cell
        self.maze_map[start_row, start_col] = OPEN_VALUE
        self.maze_state[start_row, start_col] = 1
        self.memory = [(start_row, start_col)]

        while self.memory:
            cur_row, cur_col = self.memory[-1]
            options = []
            for d_row, d_col in CELL_DIRECTIONS:
                n_row = cur_row + 2 * d_row
                n_col = cur_col + 2 * d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and self.maze_state[n_row, n_col] == 0:
                    options.append((n_row, n_col, d_row, d_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col, d_row, d_col = self.rng.choice(options)
            self.maze_map[cur_row + d_row, cur_col + d_col] = OPEN_VALUE
            self.maze_map[n_row, n_col] = OPEN_VALUE
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map
