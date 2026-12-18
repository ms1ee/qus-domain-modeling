"""Depth-first-search (recursive backtracker) maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

CELL_DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze (acyclic and connected) using randomized DFS.

    maze_map   : uint8 matrix of shape (2*size+1, 2*size+1); 1 = wall, 0 = path.
    maze_state : uint8 matrix of shape (size, size); 1 = cell visited.
    memory     : DFS stack of visited cell coordinates (cell space).
    """

    def __init__(self, size: int, start_cell: Tuple[int, int] = (0, 0),
                 rng: Optional[random.Random] = None) -> None:
        if size < 1:
            raise ValueError(f"size must be positive, got {size}")
        self.size = int(size)
        self.start_point: Tuple[int, int] = (int(start_cell[0]), int(start_cell[1]))
        self.rng = rng if rng is not None else random.Random()
        dim = 2 * self.size + 1
        self.maze_map = np.ones((dim, dim), dtype=np.uint8)
        self.maze_state = np.zeros((self.size, self.size), dtype=np.uint8)
        self.memory: List[Tuple[int, int]] = []

    def generate(self) -> np.ndarray:
        """Carve the maze starting from the configured start cell."""
        s_row, s_col = self.start_point
        self.maze_state[s_row, s_col] = 1
        self.maze_map[2 * s_row + 1, 2 * s_col + 1] = 0
        self.memory = [(s_row, s_col)]

        while self.memory:
            row, col = self.memory[-1]
            unvisited = []
            for d_row, d_col in CELL_DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if (0 <= n_row < self.size and 0 <= n_col < self.size
                        and self.maze_state[n_row, n_col] == 0):
                    unvisited.append((n_row, n_col, d_row, d_col))
            if not unvisited:
                self.memory.pop()
                continue
            n_row, n_col, d_row, d_col = self.rng.choice(unvisited)
            self.maze_state[n_row, n_col] = 1
            # Open the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.memory.append((n_row, n_col))
        return self.maze_map
