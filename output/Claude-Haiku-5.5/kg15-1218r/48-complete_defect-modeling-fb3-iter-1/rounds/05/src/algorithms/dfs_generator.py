"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS, OPEN, WALL


class DFSGenerator:
    """Generates mazes by randomized depth-first search over the cell lattice.

    Cells live at odd [row, column] positions; walls separate neighbouring
    cells and are opened when the search carves a passage.

    Attributes:
        maze_state: boolean visit-status matrix of the last generation.
        memory: DFS stack of cells (the recorded search states).
    """

    algorithm_name = "dfs"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []

    def generate(self, rows: int, cols: int, start_point: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of shape (rows, cols) starting from an odd cell.

        Args:
            rows: number of matrix rows (>= 2).
            cols: number of matrix columns (>= 2).
            start_point: (row, column) of a cell with odd coordinates.

        Returns:
            uint8 matrix with values 0 (open) and 1 (wall).
        """
        start_row, start_col = start_point
        maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        maze_state = np.zeros((rows, cols), dtype=bool)
        self.maze_state = maze_state
        self.memory = [(start_row, start_col)]

        maze_state[start_row, start_col] = True
        maze_map[start_row, start_col] = OPEN

        while self.memory:
            row, col = self.memory[-1]
            unvisited = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and not maze_state[n_row, n_col]:
                    unvisited.append((d_row, d_col, n_row, n_col))
            if not unvisited:
                # Dead end: backtrack.
                self.memory.pop()
                continue
            d_row, d_col, n_row, n_col = self.rng.choice(unvisited)
            maze_map[row + d_row, col + d_col] = OPEN
            maze_map[n_row, n_col] = OPEN
            maze_state[n_row, n_col] = True
            self.memory.append((n_row, n_col))

        return maze_map
