"""Prim's algorithm maze generation using a wall-status vector."""

import random
from typing import Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS


class PrimGenerator:
    """Generates perfect mazes with randomised Prim's algorithm.

    wall_status_vector has shape (rows, cols, 5):
      channel 0: visited flag (1 = node already in the maze)
      channel 1: wall status up    (1 = wall, 0 = open)
      channel 2: wall status down
      channel 3: wall status left
      channel 4: wall status right
    """

    def __init__(self, rows: int, cols: int, rng: Optional[random.Random] = None) -> None:
        self.rows = rows
        self.cols = cols
        self.rng = rng if rng is not None else random.Random()
        self.wall_status_vector = np.zeros((rows, cols, 5), dtype=np.uint8)
        self.wall_status_vector[:, :, 1:] = 1
        # memory: frontier walls as (row, col, direction_index) tuples.
        self.memory: list = []

    def _push_frontier(self, r: int, c: int) -> None:
        for d, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < self.rows and 0 <= nc < self.cols and self.wall_status_vector[nr, nc, 0] == 0:
                self.memory.append((r, c, d))

    def generate(self, start_point: Tuple[int, int]) -> np.ndarray:
        """Generate a maze starting from a passage node (even coordinates)."""
        sr, sc = int(start_point[0]), int(start_point[1])
        vec = self.wall_status_vector
        vec[:, :, 0] = 0
        vec[:, :, 1:] = 1
        self.memory = []

        vec[sr, sc, 0] = 1
        self._push_frontier(sr, sc)

        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            r, c, d = self.memory.pop()
            dr, dc = DIRECTIONS[d]
            nr, nc = r + 2 * dr, c + 2 * dc
            if vec[nr, nc, 0]:
                continue
            # Open the wall on both sides and mark the new node visited.
            vec[r, c, 1 + d] = 0
            vec[nr, nc, 1 + (d ^ 1)] = 0
            vec[nr, nc, 0] = 1
            self._push_frontier(nr, nc)

        return self.to_maze_matrix()

    def to_maze_matrix(self) -> np.ndarray:
        """Convert the wall-status vector into a standard 0/1 maze matrix."""
        maze = np.ones((self.rows, self.cols), dtype=np.uint8)
        for r in range(0, self.rows, 2):
            for c in range(0, self.cols, 2):
                maze[r, c] = 0
                for d, (dr, dc) in enumerate(DIRECTIONS):
                    if self.wall_status_vector[r, c, 1 + d] == 0:
                        maze[r + dr, c + dc] = 0
        return maze
