"""Prim's algorithm maze generation."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.generation_setup import crop_to_size, prepare_generation
from utils.grid_utils import (
    DIRECTIONS,
    OPEN,
    WALL,
    cell_to_matrix,
    farthest_cell,
)


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm.

    Each cell is described by a depth-5 record:
        index 0: visit flag
        index 1: up wall status
        index 2: down wall status
        index 3: left wall status
        index 4: right wall status
    (wall status: 1 = wall present, 0 = passage removed)

    Attributes:
        size: side length of the returned maze matrix.
        cells: number of cells per side used for carving.
        cell_info: array of shape (cells, cells, 5), dtype uint8.
        memory: frontier list of (row, col, direction_index) edges.
    """

    def __init__(self, size: Any, start_point: Any = None, seed: Optional[int] = None) -> None:
        self.size, self.cells, self.start_cell = prepare_generation(size, start_point)
        self.rng = random.Random(seed)
        self.cell_info = np.zeros((self.cells, self.cells, 5), dtype=np.uint8)
        self.cell_info[:, :, 1:] = 1
        self.memory: List[Tuple[int, int, int]] = []
        self.generation_time = 0.0

    @property
    def visit_flags(self) -> np.ndarray:
        """Visit flags for every cell (cells x cells)."""
        return self.cell_info[:, :, 0]

    @property
    def wall_status(self) -> np.ndarray:
        """Wall statuses for every cell (cells x cells x 4)."""
        return self.cell_info[:, :, 1:]

    def _add_frontier(self, row: int, col: int) -> None:
        n = self.cells
        for d_idx, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < n and 0 <= n_col < n and not self.visit_flags[n_row, n_col]:
                self.memory.append((row, col, d_idx))

    def generate(self) -> Dict[str, Any]:
        """Generate the maze and return matrix, endpoints and generation time."""
        started = time.perf_counter()
        n = self.cells
        self.cell_info = np.zeros((n, n, 5), dtype=np.uint8)
        self.cell_info[:, :, 1:] = 1
        self.memory = []

        r0, c0 = self.start_cell
        self.cell_info[r0, c0, 0] = 1
        self._add_frontier(r0, c0)
        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            row, col, d_idx = self.memory.pop()
            d_row, d_col = DIRECTIONS[d_idx]
            n_row, n_col = row + d_row, col + d_col
            if not (0 <= n_row < n and 0 <= n_col < n) or self.visit_flags[n_row, n_col]:
                continue
            self.cell_info[row, col, 1 + d_idx] = 0
            self.cell_info[n_row, n_col, 1 + (d_idx ^ 1)] = 0
            self.cell_info[n_row, n_col, 0] = 1
            self._add_frontier(n_row, n_col)

        full = self._to_matrix()
        maze = crop_to_size(full, self.size)
        start_matrix = cell_to_matrix(r0, c0)
        end_matrix = farthest_cell(maze, start_matrix)
        self.generation_time = time.perf_counter() - started
        return {
            "maze_matrix": maze,
            "start_point": [start_matrix[0], start_matrix[1]],
            "end_point": [end_matrix[0], end_matrix[1]],
            "generation_time": self.generation_time,
        }

    def _to_matrix(self) -> np.ndarray:
        """Convert the cell wall statuses into the full 0/1 grid."""
        n = self.cells
        dim = 2 * n + 1
        maze = np.full((dim, dim), WALL, dtype=np.uint8)
        info = self.cell_info
        for r in range(n):
            for c in range(n):
                maze[2 * r + 1, 2 * c + 1] = OPEN
                if not info[r, c, 1]:
                    maze[2 * r, 2 * c + 1] = OPEN
                if not info[r, c, 2]:
                    maze[2 * r + 2, 2 * c + 1] = OPEN
                if not info[r, c, 3]:
                    maze[2 * r + 1, 2 * c] = OPEN
                if not info[r, c, 4]:
                    maze[2 * r + 1, 2 * c + 2] = OPEN
        return maze
