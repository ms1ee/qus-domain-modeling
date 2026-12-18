"""Depth-first (recursive backtracker) maze generation."""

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


class DFSGenerator:
    """Generates acyclic, connected mazes with an explicit DFS stack.

    ``maze_map`` holds the maze (1 = wall, 0 = path) and ``maze_state`` holds the
    visit status of each logical cell. ``memory`` is the DFS stack of cells.
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []

    def generate(self, size, start_point=(0, 0)) -> GenerationResult:
        """Generate a maze of shape ``size`` starting from ``start_point``."""
        rows, cols = parse_size(size)
        s_row, s_col = parse_start_point(start_point, rows, cols)
        n_rows, n_cols = cell_grid_shape(rows, cols)

        began = time.perf_counter()
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((n_rows, n_cols), dtype=np.uint8)
        self.memory = []

        c_row, c_col = start_to_cell(s_row, s_col, n_rows, n_cols)
        self.maze_state[c_row, c_col] = 1
        m_row, m_col = cell_to_matrix(c_row, c_col)
        self.maze_map[m_row, m_col] = 0
        self.memory.append((c_row, c_col))

        while self.memory:
            cur_row, cur_col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_r, n_c = cur_row + d_row, cur_col + d_col
                if 0 <= n_r < n_rows and 0 <= n_c < n_cols and self.maze_state[n_r, n_c] == 0:
                    options.append((n_r, n_c))
            if not options:
                self.memory.pop()
                continue
            n_r, n_c = self._rng.choice(options)
            # Open the wall between the current cell and the chosen neighbour.
            self.maze_map[cur_row + n_r + 1, cur_col + n_c + 1] = 0
            m_row, m_col = cell_to_matrix(n_r, n_c)
            self.maze_map[m_row, m_col] = 0
            self.maze_state[n_r, n_c] = 1
            self.memory.append((n_r, n_c))

        elapsed = time.perf_counter() - began

        start_matrix = list(cell_to_matrix(c_row, c_col))
        end_matrix = list(cell_to_matrix(n_rows - 1, n_cols - 1))
        return GenerationResult(
            maze_matrix=self.maze_map,
            generation_time=elapsed,
            start_point=[int(start_matrix[0]), int(start_matrix[1])],
            end_point=[int(end_matrix[0]), int(end_matrix[1])],
            algorithm="dfs",
        )
