"""Depth-first (recursive backtracker) maze generation.

Cells lie on a lattice whose parity matches the start point: the cell at lattice
index (i, j) sits at matrix position (off_r + 2*i, off_c + 2*j), where
off_r = start_row % 2 and off_c = start_col % 2. Passages between neighbouring
cells are carved at the coordinate in between, producing an acyclic, connected
maze that always contains the requested start point as an open cell.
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
        start_row, start_col = int(start_point[0]), int(start_point[1])
        off_r = start_row % 2
        off_c = start_col % 2
        cell_rows = len(range(off_r, rows, 2))
        cell_cols = len(range(off_c, cols, 2))

        # maze_map: the maze shape; maze_state: visit status per cell.
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

        cell_r0 = (start_row - off_r) // 2
        cell_c0 = (start_col - off_c) // 2

        self.memory = [(cell_r0, cell_c0)]
        self.maze_state[cell_r0, cell_c0] = 1
        self.maze_map[off_r + 2 * cell_r0, off_c + 2 * cell_c0] = 0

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
            self.maze_map[off_r + 2 * cur_row + d_row, off_c + 2 * cur_col + d_col] = 0
            self.maze_map[off_r + 2 * n_row, off_c + 2 * n_col] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        start = [start_row, start_col]
        end = list(farthest_open_cell(self.maze_map, (start_row, start_col)))
        return self.maze_map.copy(), start, end
