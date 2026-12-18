"""Recursive-backtracker (DFS) maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Sequence, Tuple

import numpy as np

from algorithms.common import anchor_for_point


class DFSGenerator:
    """Generates a perfect maze using randomized depth-first search.

    Attributes:
        maze_state: visit status matrix over cells (1 = visited).
        memory: DFS stack of visited cell indices.
    """

    def __init__(self) -> None:
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []

    def generate(self, rows: int, cols: int, start_point: Sequence[int],
                 rng: Optional[random.Random] = None) -> np.ndarray:
        """Carve a maze of shape ``(rows, cols)`` starting at ``start_point``.

        Both dimensions must be odd. Returns a uint8 matrix (0 path, 1 wall).
        """
        rng = rng or random.Random()
        maze = np.ones((rows, cols), dtype=np.uint8)
        n_rows, n_cols = (rows - 1) // 2, (cols - 1) // 2
        self.maze_state = np.zeros((n_rows, n_cols), dtype=np.uint8)

        anchor_row, anchor_col = anchor_for_point(int(start_point[0]), int(start_point[1]))
        si, sj = (anchor_row - 1) // 2, (anchor_col - 1) // 2
        self.maze_state[si, sj] = 1
        maze[2 * si + 1, 2 * sj + 1] = 0
        self.memory = [(si, sj)]

        while self.memory:
            i, j = self.memory[-1]
            neighbours = []
            for d_i, d_j in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ni, nj = i + d_i, j + d_j
                if 0 <= ni < n_rows and 0 <= nj < n_cols and not self.maze_state[ni, nj]:
                    neighbours.append((d_i, d_j))
            if not neighbours:
                self.memory.pop()
                continue
            d_i, d_j = rng.choice(neighbours)
            ni, nj = i + d_i, j + d_j
            # open the wall between the two cells, then the neighbour cell
            maze[2 * i + 1 + d_i, 2 * j + 1 + d_j] = 0
            maze[2 * ni + 1, 2 * nj + 1] = 0
            self.maze_state[ni, nj] = 1
            self.memory.append((ni, nj))

        return maze
