"""Prim-style randomized maze generation driven by opened walls."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.grid_utils import (
    Coord,
    NEIGHBOR_OFFSETS,
    cell_anchor,
    cell_grid_dims,
    cell_to_matrix,
    is_in_bounds,
    normalize_point,
    normalize_size,
)

# Index layout of each cell's state vector (depth 5).
STATE_VISITED = 0
WALL_TOP = 1
WALL_BOTTOM = 2
WALL_LEFT = 3
WALL_RIGHT = 4


class PrimGenerator:
    """Generates a perfect maze with a randomized Prim's algorithm.

    Every logical cell stores a state vector of depth 5:
    [visited flag, top wall, bottom wall, left wall, right wall].
    ``memory`` records every wall that was opened, in order.
    """

    def __init__(self, size, start_point=(1, 1), seed: Optional[int] = None) -> None:
        self.shape: Tuple[int, int] = normalize_size(size)
        self.start_point: Coord = normalize_point(start_point, "start_point")
        if not is_in_bounds(self.start_point, self.shape):
            raise ValueError(
                f"start_point {list(self.start_point)} is outside the maze of size {self.shape}"
            )
        self.rng = random.Random(seed)
        self.anchor: Coord = cell_anchor(self.start_point)
        self.cell_grid_shape: Coord = cell_grid_dims(self.shape, self.anchor)
        self.cell_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[Coord, Coord]] = []

    def _in_grid(self, row: int, col: int) -> bool:
        return 0 <= row < self.cell_grid_shape[0] and 0 <= col < self.cell_grid_shape[1]

    def generate(self) -> np.ndarray:
        rows_cells, cols_cells = self.cell_grid_shape
        state = np.zeros((rows_cells, cols_cells, 5), dtype=bool)
        state[:, :, WALL_TOP:] = True  # all walls closed initially

        s_row, s_col = self.start_point[0] // 2, self.start_point[1] // 2
        state[s_row, s_col, STATE_VISITED] = True
        self.memory = []

        frontier: List[Tuple[int, int, int]] = []
        for d, (d_row, d_col) in enumerate(NEIGHBOR_OFFSETS):
            if self._in_grid(s_row + d_row, s_col + d_col):
                frontier.append((s_row, s_col, d))

        while frontier:
            pick = self.rng.randrange(len(frontier))
            frontier[pick], frontier[-1] = frontier[-1], frontier[pick]
            c_row, c_col, d = frontier.pop()
            d_row, d_col = NEIGHBOR_OFFSETS[d]
            n_row, n_col = c_row + d_row, c_col + d_col
            if state[n_row, n_col, STATE_VISITED]:
                continue
            # Open the wall between the frontier cell and the new cell.
            state[c_row, c_col, 1 + d] = False
            state[n_row, n_col, 1 + (d ^ 1)] = False
            state[n_row, n_col, STATE_VISITED] = True
            self.memory.append(((c_row, c_col), (n_row, n_col)))
            for nd, (nd_row, nd_col) in enumerate(NEIGHBOR_OFFSETS):
                m_row, m_col = n_row + nd_row, n_col + nd_col
                if self._in_grid(m_row, m_col) and not state[m_row, m_col, STATE_VISITED]:
                    frontier.append((n_row, n_col, nd))

        self.cell_state = state

        # Convert the wall-status structure into the standard maze matrix.
        maze_map = np.ones(self.shape, dtype=np.int32)
        for i in range(rows_cells):
            for j in range(cols_cells):
                m_row, m_col = cell_to_matrix((i, j), self.anchor)
                maze_map[m_row, m_col] = 0
                for d, (d_row, d_col) in enumerate(NEIGHBOR_OFFSETS):
                    if not state[i, j, 1 + d] and self._in_grid(i + d_row, j + d_col):
                        maze_map[m_row + d_row, m_col + d_col] = 0
        return maze_map
