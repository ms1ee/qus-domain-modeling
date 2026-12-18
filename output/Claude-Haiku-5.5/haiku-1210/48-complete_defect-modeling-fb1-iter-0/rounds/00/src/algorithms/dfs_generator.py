"""Depth-first search (recursive backtracker) maze generator."""

from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from algorithms._common import DIRECTIONS


class DFSGenerator:
    """Carves a perfect maze using an explicit DFS stack.

    Attributes:
        memory: Stack of cell coordinates (cell grid indices) for DFS states.
        maze_state: Cell visit status matrix (1 visited, 0 unvisited).
    """

    name = "dfs"

    def __init__(self) -> None:
        self.memory: List[Tuple[int, int]] = []
        self.maze_state: np.ndarray = np.zeros((0, 0), dtype=np.uint8)

    def generate(self, cell_rows: int, cell_cols: int, start_cell: Tuple[int, int], rng: random.Random) -> np.ndarray:
        """Generate a maze matrix of shape (2*cell_rows+1, 2*cell_cols+1).

        Args:
            cell_rows: Number of cell rows.
            cell_cols: Number of cell columns.
            start_cell: Starting cell index (row, col) in cell grid.
            rng: Random generator used to choose neighbours.

        Returns:
            uint8 matrix where 0 is open and 1 is wall.
        """
        height, width = 2 * cell_rows + 1, 2 * cell_cols + 1
        maze = np.ones((height, width), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.memory = []

        sr, sc = start_cell
        self.maze_state[sr, sc] = 1
        maze[2 * sr + 1, 2 * sc + 1] = 0
        self.memory.append((sr, sc))

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and self.maze_state[nr, nc] == 0:
                    options.append((nr, nc, dr, dc))
            if not options:
                self.memory.pop()
                continue
            nr, nc, dr, dc = rng.choice(options)
            maze[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
            maze[2 * nr + 1, 2 * nc + 1] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))
        return maze
