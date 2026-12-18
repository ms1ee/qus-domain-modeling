"""Depth-first search (recursive backtracker) maze generator."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from common import DIRECTIONS, OPEN, WALL


class DFSGenerator:
    """Generates a perfect maze using an iterative DFS with a stack.

    The maze has cells at odd coordinates; walls occupy the even
    coordinates between them. The matrix shape is (2n+1, 2n+1) for n cells
    per side.
    """

    name = "dfs"

    def __init__(self, size: int, seed: Optional[int] = None):
        if isinstance(size, bool) or not isinstance(size, int) or size < 1:
            raise ValueError(f"maze size must be a positive integer, got {size!r}")
        self.size = size
        self.rng = random.Random(seed)
        n = size
        self.maze_map = np.full((2 * n + 1, 2 * n + 1), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((n, n), dtype=np.uint8)  # 0 unvisited, 1 visited
        self.memory: List[Tuple[int, int]] = []

    def generate(self, start_cell: Tuple[int, int] = (0, 0)) -> np.ndarray:
        """Carve a maze starting from the given cell index (not matrix index).

        Returns:
            A copy of the maze matrix (uint8, values 0 and 1).
        """
        n = self.size
        s_row, s_col = start_cell
        if not (0 <= s_row < n and 0 <= s_col < n):
            raise ValueError(f"start cell {start_cell} is outside the {n}x{n} cell grid")

        self.maze_map.fill(WALL)
        self.maze_state.fill(0)
        self.memory = []

        self.maze_map[2 * s_row + 1, 2 * s_col + 1] = OPEN
        self.maze_state[s_row, s_col] = 1
        self.memory.append((s_row, s_col))
        stack: List[Tuple[int, int]] = [(s_row, s_col)]

        while stack:
            row, col = stack[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < n and 0 <= n_col < n and not self.maze_state[n_row, n_col]:
                    candidates.append((n_row, n_col, d_row, d_col))
            if not candidates:
                stack.pop()
                continue
            n_row, n_col, d_row, d_col = self.rng.choice(candidates)
            self.maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = OPEN
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = OPEN
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))
            stack.append((n_row, n_col))

        return self.maze_map.copy()
