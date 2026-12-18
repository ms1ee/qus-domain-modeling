"""Prim's algorithm based maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

# Wall directions in cell space: N, E, S, W.
WALL_DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (0, 1), (1, 0), (0, -1))
OPPOSITE = {0: 2, 1: 3, 2: 0, 3: 1}

# Channel layout of wall_status (depth 5):
#   0 -> visited flag, 1 -> N wall, 2 -> E wall, 3 -> S wall, 4 -> W wall
VISITED = 0


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm.

    wall_status : uint8 array of shape (size, size, 5) holding the visit flag
                  and the four wall statuses (1 = wall present) for each cell.
    memory      : list of frontier walls as (row, col, direction) tuples.
    """

    def __init__(self, size: int, start_cell: Tuple[int, int] = (0, 0),
                 rng: Optional[random.Random] = None) -> None:
        if size < 1:
            raise ValueError(f"size must be positive, got {size}")
        self.size = int(size)
        self.start_point: Tuple[int, int] = (int(start_cell[0]), int(start_cell[1]))
        self.rng = rng if rng is not None else random.Random()
        self.wall_status = np.zeros((self.size, self.size, 5), dtype=np.uint8)
        self.wall_status[:, :, 1:] = 1
        self.memory: List[Tuple[int, int, int]] = []

    def _in_bounds(self, row: int, col: int) -> bool:
        return 0 <= row < self.size and 0 <= col < self.size

    def _add_walls(self, row: int, col: int) -> None:
        for direction in range(4):
            if self.wall_status[row, col, 1 + direction] == 1:
                self.memory.append((row, col, direction))

    def generate(self) -> np.ndarray:
        """Carve the maze and return the matrix form."""
        s_row, s_col = self.start_point
        self.wall_status[s_row, s_col, VISITED] = 1
        self.memory = []
        self._add_walls(s_row, s_col)

        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            row, col, direction = self.memory.pop()
            d_row, d_col = WALL_DIRECTIONS[direction]
            n_row, n_col = row + d_row, col + d_col
            if not self._in_bounds(n_row, n_col):
                continue
            if self.wall_status[n_row, n_col, VISITED] == 1:
                continue
            # Open the wall on both sides and visit the new cell.
            self.wall_status[row, col, 1 + direction] = 0
            self.wall_status[n_row, n_col, 1 + OPPOSITE[direction]] = 0
            self.wall_status[n_row, n_col, VISITED] = 1
            self._add_walls(n_row, n_col)
        return self.to_maze_matrix()

    def to_maze_matrix(self) -> np.ndarray:
        """Convert the wall status representation to a standard maze matrix."""
        dim = 2 * self.size + 1
        maze = np.ones((dim, dim), dtype=np.uint8)
        for row in range(self.size):
            for col in range(self.size):
                maze[2 * row + 1, 2 * col + 1] = 0
                if col + 1 < self.size and self.wall_status[row, col, 2] == 0:
                    maze[2 * row + 1, 2 * col + 2] = 0
                if row + 1 < self.size and self.wall_status[row, col, 3] == 0:
                    maze[2 * row + 2, 2 * col + 1] = 0
        return maze
