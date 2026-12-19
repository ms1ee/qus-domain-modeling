"""Depth-first (recursive backtracker) maze generation."""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

Cell = Tuple[int, int]
_DIRECTIONS: Tuple[Cell, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generate a perfect maze with iterative depth-first search.

    Attributes
    ----------
    maze_map : numpy.ndarray
        Matrix of shape ``(size, size)``; ``1`` is a wall, ``0`` a passage.
    maze_state : numpy.ndarray
        ``(cells, cells)`` visit status of logical cells (``1`` = visited).
    memory : list
        DFS stack of logical cells used for backtracking.
    """

    def __init__(self, size: int, rng: random.Random | None = None) -> None:
        self.size = int(size)
        self.cells = (self.size - 1) // 2
        self.maze_map = np.ones((self.size, self.size), dtype=np.uint8)
        self.maze_state = np.zeros((self.cells, self.cells), dtype=np.uint8)
        self.memory: List[Cell] = []
        self.rng = rng if rng is not None else random.Random()

    def generate(self, start_cell: Cell) -> np.ndarray:
        """Carve a maze starting from ``start_cell`` (logical cell coordinates)."""
        n = self.cells
        start_row, start_col = start_cell
        self.maze_state[start_row, start_col] = 1
        self.maze_map[2 * start_row + 1, 2 * start_col + 1] = 0
        self.memory = [(start_row, start_col)]

        while self.memory:
            row, col = self.memory[-1]
            unvisited = []
            for d_row, d_col in _DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < n and 0 <= n_col < n and self.maze_state[n_row, n_col] == 0:
                    unvisited.append((n_row, n_col))
            if not unvisited:
                self.memory.pop()
                continue
            n_row, n_col = self.rng.choice(unvisited)
            # Open the passage between the two cells, then the cell itself.
            self.maze_map[row + n_row + 1, col + n_col + 1] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))
        return self.maze_map
