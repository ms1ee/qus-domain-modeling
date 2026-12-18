"""Depth-first (recursive backtracker) maze generation.

The generator works on a grid of logical cells stored at even matrix
coordinates. Passages between cells are carved at the midpoints. A
`memory` stack records the DFS state; unvisited neighbours are chosen at
random and the search backtracks when a cell has no unvisited neighbour.
"""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import cell_grid_size, snap_to_cell, validate_size
from utils.grid import NEIGHBOR_OFFSETS


class DFSGenerator:
    """Generates perfect (acyclic, connected) mazes with depth-first search."""

    def __init__(self) -> None:
        self.memory: List[Tuple[int, int]] = []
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

        # maze_map: the maze shape; maze_state: visit status of each logical cell
        self.maze_map = np.ones((size, size), dtype=np.uint8)
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)
        self.memory = []

        start_cell = (start[0] // 2, start[1] // 2)
        self.maze_state[start_cell] = 1
        self.maze_map[start] = 0
        self.memory.append(start_cell)

        while self.memory:
            ci, cj = self.memory[-1]
            options = []
            for dr, dc in NEIGHBOR_OFFSETS:
                ni, nj = ci + dr, cj + dc
                if 0 <= ni < cells and 0 <= nj < cells and self.maze_state[ni, nj] == 0:
                    options.append((ni, nj))
            if not options:
                # Backtrack
                self.memory.pop()
                continue
            ni, nj = rng.choice(options)
            # Carve the passage between cell (ci, cj) and (ni, nj) and the new cell
            self.maze_map[ci + ni, cj + nj] = 0
            self.maze_map[2 * ni, 2 * nj] = 0
            self.maze_state[ni, nj] = 1
            self.memory.append((ni, nj))

        return self.maze_map
