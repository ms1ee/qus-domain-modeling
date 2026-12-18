"""Depth-first-search maze generation (recursive backtracker, iterative form)."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.generation_utils import cell_count, resolve_size, resolve_start_point

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generate a perfect (acyclic, fully connected) maze using DFS.

    Attributes:
        size: matrix side length.
        start_point: matrix coordinate [row, column] of the starting cell.
        memory: DFS stack of cell indices, recording the search state.
        maze_map: generated uint8 matrix (0 = passage, 1 = wall).
        maze_state: visit status matrix over cells (1 = visited).
    """

    ALGORITHM_NAME = "DFS"

    def __init__(self, size, start_point=None, seed: Optional[int] = None) -> None:
        self.size = resolve_size(size)
        self.cells = cell_count(self.size)
        if start_point is None:
            start_point = [0, 0]
        self.start_point: List[int] = resolve_start_point(self.size, start_point)
        self.memory: List[Tuple[int, int]] = []
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self._rng = random.Random(seed)

    @property
    def end_point(self) -> List[int]:
        """Bottom-right cell in matrix coordinates."""
        last = 2 * (self.cells - 1) + 1
        return [last, last]

    def generate(self) -> np.ndarray:
        """Carve a maze and return the uint8 matrix."""
        n = self.cells
        maze = np.ones((self.size, self.size), dtype=np.uint8)
        state = np.zeros((n, n), dtype=np.uint8)

        start_row, start_col = self.start_point
        start_cell = (start_row // 2, start_col // 2)
        maze[start_row, start_col] = 0
        state[start_cell] = 1
        self.memory = [start_cell]

        while self.memory:
            cell_row, cell_col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = cell_row + d_row, cell_col + d_col
                if 0 <= n_row < n and 0 <= n_col < n and state[n_row, n_col] == 0:
                    options.append((d_row, d_col))
            if not options:
                self.memory.pop()
                continue
            d_row, d_col = self._rng.choice(options)
            n_row, n_col = cell_row + d_row, cell_col + d_col
            # Open the wall between the current cell and the chosen neighbour.
            maze[2 * cell_row + 1 + d_row, 2 * cell_col + 1 + d_col] = 0
            maze[2 * n_row + 1, 2 * n_col + 1] = 0
            state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        self.maze_map = maze
        self.maze_state = state
        return maze
