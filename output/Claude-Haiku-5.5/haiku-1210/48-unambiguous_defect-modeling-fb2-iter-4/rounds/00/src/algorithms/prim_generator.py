"""Prim's algorithm maze generator."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from common import DIRECTIONS, OPEN, WALL


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm.

    A per-cell record vector of depth 5 is kept in ``vector``:
        index 0    -> visit flag
        index 1-4  -> wall status (up, down, left, right); True means wall
    ``visit_flags`` and ``wall_status`` are views into this vector.
    """

    name = "prim"
    WALL_INDEX = {(-1, 0): 0, (1, 0): 1, (0, -1): 2, (0, 1): 3}

    def __init__(self, size: int, seed: Optional[int] = None):
        if isinstance(size, bool) or not isinstance(size, int) or size < 1:
            raise ValueError(f"maze size must be a positive integer, got {size!r}")
        self.size = size
        self.rng = random.Random(seed)
        n = size
        self.vector = np.zeros((n, n, 5), dtype=bool)
        self.visit_flags = self.vector[:, :, 0]
        self.wall_status = self.vector[:, :, 1:]
        self.maze_map = np.full((2 * n + 1, 2 * n + 1), WALL, dtype=np.uint8)
        self.memory: List[Tuple[int, int]] = []

    def generate(self, start_cell: Tuple[int, int] = (0, 0)) -> np.ndarray:
        """Generate a maze, beginning the frontier expansion at start_cell.

        Returns:
            A copy of the maze matrix (uint8, values 0 and 1).
        """
        n = self.size
        s_row, s_col = start_cell
        if not (0 <= s_row < n and 0 <= s_col < n):
            raise ValueError(f"start cell {start_cell} is outside the {n}x{n} cell grid")

        self.vector[...] = False
        self.wall_status[...] = True
        self.memory = []

        self.visit_flags[s_row, s_col] = True
        self.memory.append((s_row, s_col))
        frontier: List[Tuple[int, int, int, int]] = []
        self._add_frontier(s_row, s_col, frontier)

        while frontier:
            idx = self.rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            row, col, n_row, n_col = frontier.pop()
            if self.visit_flags[n_row, n_col]:
                continue
            d_row, d_col = n_row - row, n_col - col
            self.wall_status[row, col, self.WALL_INDEX[(d_row, d_col)]] = False
            self.wall_status[n_row, n_col, self.WALL_INDEX[(-d_row, -d_col)]] = False
            self.visit_flags[n_row, n_col] = True
            self.memory.append((n_row, n_col))
            self._add_frontier(n_row, n_col, frontier)

        self._to_matrix()
        return self.maze_map.copy()

    def _add_frontier(self, row: int, col: int, frontier: list) -> None:
        """Add edges from a visited cell to unvisited neighbouring cells."""
        n = self.size
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < n and 0 <= n_col < n and not self.visit_flags[n_row, n_col]:
                frontier.append((row, col, n_row, n_col))

    def _to_matrix(self) -> None:
        """Convert the cell wall-status records into the standard maze matrix."""
        n = self.size
        self.maze_map.fill(WALL)
        for row in range(n):
            for col in range(n):
                r_m, c_m = 2 * row + 1, 2 * col + 1
                self.maze_map[r_m, c_m] = OPEN
                if not self.wall_status[row, col, 0]:
                    self.maze_map[r_m - 1, c_m] = OPEN
                if not self.wall_status[row, col, 1]:
                    self.maze_map[r_m + 1, c_m] = OPEN
                if not self.wall_status[row, col, 2]:
                    self.maze_map[r_m, c_m - 1] = OPEN
                if not self.wall_status[row, col, 3]:
                    self.maze_map[r_m, c_m + 1] = OPEN
