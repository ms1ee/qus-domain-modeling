"""Prim's algorithm maze generation.

Each candidate wall is stored in `wall_status_vector` as a record of depth 5:
    [wall_row, wall_col, origin_row, origin_col, status]
where (origin_row, origin_col) is the visited cell (matrix coordinates) that
introduced the wall, the far cell is 2 * wall - origin, and status is
0 (closed) or 1 (opened). Opened walls are recorded in `memory`.
"""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import cell_grid_size, snap_to_cell, validate_size
from utils.grid import NEIGHBOR_OFFSETS


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm."""

    def __init__(self) -> None:
        self.memory: List[list] = []
        self.wall_status_vector: List[list] = []
        self.frontier: List[list] = []
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None

    def generate(self, size, start_point=None, seed: Optional[int] = None) -> np.ndarray:
        """Generate a size x size maze.

        Args:
            size: Maze dimension (>= 3).
            start_point: [row, col] starting position (default [0, 0]).
            seed: Optional random seed for reproducibility.

        Returns:
            uint8 matrix with 0 for paths and 1 for walls.
        """
        size = validate_size(size)
        if start_point is None:
            start_point = (0, 0)
        start = snap_to_cell(start_point, size)
        cells = cell_grid_size(size)
        rng = random.Random(seed)

        self.maze_map = np.ones((size, size), dtype=np.uint8)
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)
        self.memory = []
        self.wall_status_vector = []
        self.frontier = []

        self._visit(start, cells)
        while self.frontier:
            idx = rng.randrange(len(self.frontier))
            entry = self.frontier[idx]
            # Swap-remove the chosen wall from the frontier
            self.frontier[idx] = self.frontier[-1]
            self.frontier.pop()

            wall_r, wall_c, origin_r, origin_c, _ = entry
            far = (2 * wall_r - origin_r, 2 * wall_c - origin_c)
            if self.maze_state[far[0] // 2, far[1] // 2]:
                continue  # both sides already belong to the maze
            entry[4] = 1
            self.maze_map[wall_r, wall_c] = 0
            self.memory.append(entry)
            self._visit(far, cells)

        return self.maze_map

    def _visit(self, point: Tuple[int, int], cells: int) -> None:
        """Mark a cell as part of the maze and register its closed walls."""
        r, c = point
        self.maze_state[r // 2, c // 2] = 1
        self.maze_map[r, c] = 0
        limit = 2 * (cells - 1)
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr <= limit and 0 <= nc <= limit and self.maze_state[nr // 2, nc // 2] == 0:
                entry = [(r + nr) // 2, (c + nc) // 2, r, c, 0]
                self.wall_status_vector.append(entry)
                self.frontier.append(entry)
