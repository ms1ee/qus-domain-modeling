"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import OPEN, WALL

Cell = Tuple[int, int]


class DFSGenerator:
    """Generate perfect mazes with an iterative randomized depth-first search.

    Attributes:
        maze_map: uint8 matrix of shape (2*rows+1, 2*cols+1); 1 = wall, 0 = path.
        maze_state: uint8 matrix of shape (rows, cols); visit status of each cell.
        memory: list recording the order in which cells were visited.
    """

    DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Cell] = []

    def generate(self, rows: int, cols: int, start_cell: Cell = (0, 0)) -> np.ndarray:
        """Carve a maze over a rows x cols cell grid starting from start_cell."""
        maze_map = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
        maze_state = np.zeros((rows, cols), dtype=np.uint8)
        memory: List[Cell] = []

        s_row, s_col = start_cell
        maze_state[s_row, s_col] = 1
        maze_map[2 * s_row + 1, 2 * s_col + 1] = OPEN
        stack: List[Cell] = [(s_row, s_col)]
        memory.append((s_row, s_col))

        while stack:
            row, col = stack[-1]
            candidates: List[Cell] = []
            for d_row, d_col in self.DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                    candidates.append((n_row, n_col))
            if not candidates:
                stack.pop()
                continue
            n_row, n_col = self._rng.choice(candidates)
            # Open the wall between the current cell and the chosen neighbour.
            maze_map[2 * row + 1 + (n_row - row), 2 * col + 1 + (n_col - col)] = OPEN
            maze_map[2 * n_row + 1, 2 * n_col + 1] = OPEN
            maze_state[n_row, n_col] = 1
            stack.append((n_row, n_col))
            memory.append((n_row, n_col))

        self.maze_map = maze_map
        self.maze_state = maze_state
        self.memory = memory
        return maze_map
