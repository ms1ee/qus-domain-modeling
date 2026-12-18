"""Depth-first (recursive backtracker) maze generation, implemented iteratively."""

from __future__ import annotations

import random
from typing import List, Optional, Sequence, Tuple

import numpy as np

from algorithms.grid_utils import DIRECTIONS, PATH_VALUE, WALL_VALUE


class DFSGenerator:
    """Generates a perfect (acyclic, connected) maze with depth-first search.

    Attributes:
        maze_map: uint8 matrix, 0 = path, 1 = wall.
        maze_state: uint8 matrix, 1 = cell visited during generation.
        memory: stack of coordinates recording the DFS state.
    """

    def __init__(self) -> None:
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []

    def generate(self, shape: Sequence[int], start_point: Sequence[int],
                 rng: Optional[random.Random] = None) -> np.ndarray:
        """Generate a maze of the given shape starting the DFS at start_point.

        start_point must be a lattice cell (odd row and column).
        """
        rows, cols = int(shape[0]), int(shape[1])
        rng = rng if rng is not None else random.Random()
        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.memory = []

        origin = (int(start_point[0]), int(start_point[1]))
        self._open(origin)
        self.memory.append(origin)

        while self.memory:
            r, c = self.memory[-1]
            candidates = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 0 <= nr < rows and 0 <= nc < cols and self.maze_state[nr, nc] == 0:
                    candidates.append((nr, nc, r + dr, c + dc))
            if not candidates:
                self.memory.pop()
                continue
            nr, nc, wr, wc = candidates[rng.randrange(len(candidates))]
            self.maze_map[wr, wc] = PATH_VALUE
            self._open((nr, nc))
            self.memory.append((nr, nc))

        return self.maze_map.copy()

    def _open(self, position: Tuple[int, int]) -> None:
        """Mark a cell as path and visited."""
        self.maze_map[position[0], position[1]] = PATH_VALUE
        self.maze_state[position[0], position[1]] = 1
