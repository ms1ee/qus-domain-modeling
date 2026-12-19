"""Depth-first (recursive backtracker) maze generation."""
from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

from .common import DIRECTIONS, last_cell_index


class DFSGenerator:
    """Generates perfect mazes with an iterative depth-first search.

    Attributes:
        maze_map: uint8 matrix, 1 = wall, 0 = passage.
        maze_state: uint8 matrix of visit status for cell positions.
        memory: list of ("push", cell) / ("pop", cell) events recording the DFS.
    """

    def __init__(self, rng: Optional[np.random.Generator] = None) -> None:
        self.rng = rng if rng is not None else np.random.default_rng()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[str, Tuple[int, int]]] = []

    def generate(self, rows: int, cols: int, start_point: Tuple[int, int]) -> np.ndarray:
        """Generate a maze of shape (rows, cols) that starts carving at start_point."""
        sr, sc = start_point
        if sr % 2 == 0 or sc % 2 == 0:
            raise ValueError("DFS start point must be on a cell position (odd row and column)")
        last_r = last_cell_index(rows)
        last_c = last_cell_index(cols)

        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.memory = []

        self.maze_map[sr, sc] = 0
        self.maze_state[sr, sc] = 1
        stack: List[Tuple[int, int]] = [(sr, sc)]
        self.memory.append(("push", (sr, sc)))

        while stack:
            r, c = stack[-1]
            candidates = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 1 <= nr <= last_r and 1 <= nc <= last_c and self.maze_state[nr, nc] == 0:
                    candidates.append((nr, nc, dr, dc))
            if candidates:
                nr, nc, dr, dc = candidates[int(self.rng.integers(len(candidates)))]
                self.maze_map[r + dr, c + dc] = 0
                self.maze_map[nr, nc] = 0
                self.maze_state[nr, nc] = 1
                stack.append((nr, nc))
                self.memory.append(("push", (nr, nc)))
            else:
                stack.pop()
                self.memory.append(("pop", (r, c)))

        return self.maze_map.copy()
