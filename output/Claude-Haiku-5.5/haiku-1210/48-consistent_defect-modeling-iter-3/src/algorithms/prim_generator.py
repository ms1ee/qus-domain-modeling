"""Prim-style randomized maze generation using a wall-status vector."""

from __future__ import annotations

import random
import time
from typing import List, Optional, Tuple

import numpy as np

from maze_utils import (
    DIRECTIONS,
    cell_grid_shape,
    cell_to_matrix,
    parse_size,
    parse_start_point,
    start_to_cell,
)
from models import GenerationResult

# Channel layout of wall_vector (last axis):
#   0: visited flag
#   1: north wall, 2: south wall, 3: west wall, 4: east wall (1 = wall present)
_VISITED = 0
_WALL_CHANNEL_OFFSET = 1


class PrimGenerator:
    """Generates perfect mazes by randomly opening frontier walls (Prim's algorithm)."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.wall_vector: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int, int]] = []

    def _add_frontier(self, row: int, col: int, n_rows: int, n_cols: int) -> None:
        for direction, (d_row, d_col) in enumerate(DIRECTIONS):
            n_r, n_c = row + d_row, col + d_col
            if 0 <= n_r < n_rows and 0 <= n_c < n_cols and not self.wall_vector[n_r, n_c, _VISITED]:
                self.memory.append((row, col, direction))

    def generate(self, size, start_point=(1, 1)) -> GenerationResult:
        """Generate a maze of shape ``size`` starting from ``start_point``."""
        rows, cols = parse_size(size)
        s_row, s_col = parse_start_point(start_point, rows, cols)
        n_rows, n_cols = cell_grid_shape(rows, cols)

        began = time.perf_counter()
        self.wall_vector = np.zeros((n_rows, n_cols, 5), dtype=np.uint8)
        self.wall_vector[:, :, _WALL_CHANNEL_OFFSET:] = 1
        self.memory = []

        c_row, c_col = start_to_cell(s_row, s_col, n_rows, n_cols)
        self.wall_vector[c_row, c_col, _VISITED] = 1
        self._add_frontier(c_row, c_col, n_rows, n_cols)

        while self.memory:
            index = self._rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            row, col, direction = self.memory.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_r, n_c = row + d_row, col + d_col
            if self.wall_vector[n_r, n_c, _VISITED]:
                continue
            self.wall_vector[row, col, direction + _WALL_CHANNEL_OFFSET] = 0
            opposite = direction ^ 1
            self.wall_vector[n_r, n_c, opposite + _WALL_CHANNEL_OFFSET] = 0
            self.wall_vector[n_r, n_c, _VISITED] = 1
            self._add_frontier(n_r, n_c, n_rows, n_cols)

        maze = self._to_maze(rows, cols, n_rows, n_cols)
        elapsed = time.perf_counter() - began

        start_matrix = cell_to_matrix(c_row, c_col)
        end_matrix = cell_to_matrix(n_rows - 1, n_cols - 1)
        return GenerationResult(
            maze_matrix=maze,
            generation_time=elapsed,
            start_point=[int(start_matrix[0]), int(start_matrix[1])],
            end_point=[int(end_matrix[0]), int(end_matrix[1])],
            algorithm="prim",
        )

    def _to_maze(self, rows: int, cols: int, n_rows: int, n_cols: int) -> np.ndarray:
        """Convert the cell wall-status vector into the standard 0/1 maze matrix."""
        maze = np.ones((rows, cols), dtype=np.int32)
        south = 2 + _WALL_CHANNEL_OFFSET - 1  # channel index of south wall
        east = 4 + _WALL_CHANNEL_OFFSET - 1   # channel index of east wall
        for r in range(n_rows):
            for c in range(n_cols):
                m_row, m_col = cell_to_matrix(r, c)
                maze[m_row, m_col] = 0
                if r + 1 < n_rows and self.wall_vector[r, c, south] == 0:
                    maze[m_row + 1, m_col] = 0
                if c + 1 < n_cols and self.wall_vector[r, c, east] == 0:
                    maze[m_row, m_col + 1] = 0
        return maze
