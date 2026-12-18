"""Maze generation with the randomized depth-first (recursive backtracker) method.

The generator works on a grid of cells located at even matrix indices.
Walls between cells are located at odd indices. The walk uses an explicit
stack stored in ``memory``.
"""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import check_cell_grid

CELL_OFFSETS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect mazes using randomized depth-first search."""

    def __init__(self) -> None:
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []

    def generate(
        self,
        rows: int,
        cols: int,
        start_cell: Tuple[int, int] = (0, 0),
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """Generate a maze of shape (rows, cols).

        Args:
            rows: odd number of matrix rows.
            cols: odd number of matrix columns.
            start_cell: starting cell in cell coordinates ([0..(rows+1)//2 - 1]).
            seed: optional random seed.

        Returns:
            uint8 matrix with 0 for open passages and 1 for walls.
        """
        check_cell_grid(rows, cols, start_cell)
        rng = random.Random(seed)
        cell_rows = (rows + 1) // 2
        cell_cols = (cols + 1) // 2
        sr, sc = int(start_cell[0]), int(start_cell[1])

        # maze_map: the maze itself (walls=1, passages=0).
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        # maze_state: visit status per cell (0 = unvisited, 1 = visited).
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.memory = [(sr, sc)]
        self.maze_state[sr, sc] = 1
        self.maze_map[2 * sr, 2 * sc] = 0

        while self.memory:
            r, c = self.memory[-1]
            candidates = []
            for dr, dc in CELL_OFFSETS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and self.maze_state[nr, nc] == 0:
                    candidates.append((dr, dc))
            if not candidates:
                self.memory.pop()
                continue
            dr, dc = rng.choice(candidates)
            nr, nc = r + dr, c + dc
            # Open the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * r + dr, 2 * c + dc] = 0
            self.maze_map[2 * nr, 2 * nc] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))

        return self.maze_map
