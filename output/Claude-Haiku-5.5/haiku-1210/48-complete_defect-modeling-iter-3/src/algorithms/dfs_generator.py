"""Depth-first (recursive backtracker) maze generation.

Cells live on even row/column indices; the passage between two neighbouring
cells is carved at the midpoint. The algorithm keeps a `memory` stack of the
current DFS path and randomly expands into unvisited cells two steps away.
"""

from __future__ import annotations

import random
from typing import Optional

import numpy as np

from algorithms.common import CELL_OFFSETS
from config import PATH_VALUE, WALL_VALUE


class DFSGenerator:
    """Generate perfect mazes with depth-first search.

    Attributes:
        maze_map: Maze matrix (1 = wall, 0 = path) of the last generation.
        maze_state: Visit status matrix (1 = cell visited).
        memory: Stack of cell coordinates describing the current DFS state.
    """

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: list = []

    def generate(self, rows: int, cols: int, start_point=(0, 0)) -> np.ndarray:
        """Generate a maze of shape (rows, cols) starting the DFS at start_point.

        Args:
            rows: Number of rows (odd).
            cols: Number of columns (odd).
            start_point: Cell coordinate [row, col] with even indices.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
        """
        sr, sc = int(start_point[0]), int(start_point[1])
        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.memory = []

        self.maze_state[sr, sc] = 1
        self.maze_map[sr, sc] = PATH_VALUE
        self.memory.append((sr, sc))

        while self.memory:
            r, c = self.memory[-1]
            candidates = []
            for dr, dc in CELL_OFFSETS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and self.maze_state[nr, nc] == 0:
                    candidates.append((nr, nc))

            if candidates:
                nr, nc = self.rng.choice(candidates)
                wall_r = (r + nr) // 2
                wall_c = (c + nc) // 2
                self.maze_map[wall_r, wall_c] = PATH_VALUE
                self.maze_map[nr, nc] = PATH_VALUE
                self.maze_state[nr, nc] = 1
                self.memory.append((nr, nc))
            else:
                # Backtrack.
                self.memory.pop()

        return self.maze_map.copy()
