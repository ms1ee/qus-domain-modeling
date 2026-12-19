"""Depth-first (recursive backtracker) maze generation."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.base import DIRECTIONS


class DFSGenerator:
    """Generates a perfect maze using randomized depth-first search.

    Attributes:
        maze_map: uint8 matrix of the maze shape (1 = wall, 0 = path).
        maze_state: visit status matrix at cell resolution (1 = visited).
        memory: DFS stack of visited cells (cell coordinates).
    """

    algorithm_name = "dfs"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []

    def generate(self, cell_rows: int, cell_cols: int, start_cell: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of (2*cell_rows+1, 2*cell_cols+1) matrix shape."""
        rows, cols = 2 * cell_rows + 1, 2 * cell_cols + 1
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.memory = []

        sr, sc = start_cell
        self.maze_state[sr, sc] = 1
        self.maze_map[2 * sr + 1, 2 * sc + 1] = 0
        self.memory.append((sr, sc))

        while self.memory:
            cr, cc = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and self.maze_state[nr, nc] == 0:
                    options.append((nr, nc, dr, dc))
            if not options:
                self.memory.pop()
                continue
            nr, nc, dr, dc = self.rng.choice(options)
            # Carve the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * cr + 1 + dr, 2 * cc + 1 + dc] = 0
            self.maze_map[2 * nr + 1, 2 * nc + 1] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))

        return self.maze_map
