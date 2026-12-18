"""Depth-first (recursive backtracker) maze generation.

The maze uses cells at even matrix coordinates (2*i, 2*j). Passages between
neighbouring cells are carved at the odd coordinate in between, producing an
acyclic, connected maze.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

from algorithms.base import DIRECTIONS, Point, farthest_open_cell


class DFSMazeGenerator:
    """Generates mazes with an explicit DFS memory stack."""

    def __init__(self, rng: Optional[np.random.Generator] = None) -> None:
        self.rng: np.random.Generator = rng if rng is not None else np.random.default_rng()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Point] = []

    def generate(
        self, size: Tuple[int, int], start_point: Point
    ) -> Tuple[np.ndarray, List[int], List[int]]:
        """Generate a maze.

        Returns (maze_matrix uint8 with 0=path and 1=wall, start, end).
        """
        rows, cols = size
        cell_rows = (rows + 1) // 2
        cell_cols = (cols + 1) // 2

        # maze_map: the maze shape; maze_state: visit status per cell.
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

        start_row = min(int(start_point[0]) // 2, cell_rows - 1)
        start_col = min(int(start_point[1]) // 2, cell_cols - 1)

        self.memory = [(start_row, start_col)]
        self.maze_state[start_row, start_col] = 1
        self.maze_map[2 * start_row, 2 * start_col] = 0

        while self.memory:
            cur_row, cur_col = self.memory[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = cur_row + d_row, cur_col + d_col
                if (
                    0 <= n_row < cell_rows
                    and 0 <= n_col < cell_cols
                    and self.maze_state[n_row, n_col] == 0
                ):
                    candidates.append((d_row, d_col, n_row, n_col))
            if not candidates:
                self.memory.pop()
                continue
            d_row, d_col, n_row, n_col = candidates[int(self.rng.integers(len(candidates)))]
            # Carve the passage between the current cell and the chosen neighbour.
            self.maze_map[2 * cur_row + d_row, 2 * cur_col + d_col] = 0
            self.maze_map[2 * n_row, 2 * n_col] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        start = [2 * start_row, 2 * start_col]
        end = list(farthest_open_cell(self.maze_map, (start[0], start[1])))
        return self.maze_map.copy(), start, end
