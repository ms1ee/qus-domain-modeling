"""Depth-first search (recursive backtracker) maze generator."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from .common import DIRECTIONS


class DFSGenerator:
    """Carve a perfect maze using an iterative depth-first search."""

    name = "dfs"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self.max_memory_depth = 0

    def generate(
        self, cell_rows: int, cell_cols: int, start_cell: Tuple[int, int]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Generate a maze.

        Args:
            cell_rows: number of cell rows.
            cell_cols: number of cell columns.
            start_cell: cell index (row, col) where carving starts.

        Returns:
            (maze_map, maze_state) where ``maze_map`` is the uint8 maze matrix
            of shape (2*cell_rows+1, 2*cell_cols+1) and ``maze_state`` is the
            boolean visit-status matrix of shape (cell_rows, cell_cols).
        """
        maze_map = np.ones((2 * cell_rows + 1, 2 * cell_cols + 1), dtype=np.uint8)
        maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)
        memory: List[Tuple[int, int]] = []  # DFS stack of visited cells
        self.max_memory_depth = 0

        sr, sc = start_cell
        maze_state[sr, sc] = True
        maze_map[2 * sr + 1, 2 * sc + 1] = 0
        memory.append((sr, sc))

        while memory:
            self.max_memory_depth = max(self.max_memory_depth, len(memory))
            r, c = memory[-1]
            candidates = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not maze_state[nr, nc]:
                    candidates.append((nr, nc, dr, dc))
            if not candidates:
                memory.pop()  # backtrack
                continue
            nr, nc, dr, dc = self._rng.choice(candidates)
            maze_state[nr, nc] = True
            maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = 0  # carve wall between cells
            maze_map[2 * nr + 1, 2 * nc + 1] = 0
            memory.append((nr, nc))

        return maze_map, maze_state
