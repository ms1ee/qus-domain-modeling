"""Depth-first (recursive backtracker) maze generation."""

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


class DFSGenerator:
    """Generates a perfect maze by randomized depth-first search.

    Attributes:
        shape: (rows, columns) of the maze matrix.
        start_point: [row, column] starting cell of the DFS.
        memory: stack of visited logical cells (the DFS state record).
        maze_map: the generated maze matrix (uint8, 0 = path, 1 = wall).
        maze_state: visit status matrix over logical cells.
    """

    def __init__(self, size, start_point=(0, 0), seed: Optional[int] = None) -> None:
        self.shape: Tuple[int, int] = normalize_size(size)
        self.start_point: Coord = normalize_point(start_point, "start_point")
        if not is_in_bounds(self.start_point, self.shape):
            raise ValueError(
                f"start_point {list(self.start_point)} is outside the maze of size {self.shape}"
            )
        self.rng = random.Random(seed)
        self.anchor: Coord = cell_anchor(self.start_point)
        self.cell_grid_shape: Coord = cell_grid_dims(self.shape, self.anchor)
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Coord] = []

    def generate(self) -> np.ndarray:
        rows_cells, cols_cells = self.cell_grid_shape
        maze_map = np.ones(self.shape, dtype=np.uint8)
        maze_state = np.zeros((rows_cells, cols_cells), dtype=bool)

        start_cell = (self.start_point[0] // 2, self.start_point[1] // 2)
        maze_state[start_cell] = True
        maze_map[cell_to_matrix(start_cell, self.anchor)] = 0
        self.memory = [start_cell]

        while self.memory:
            c_row, c_col = self.memory[-1]
            unvisited: List[Coord] = []
            for d_row, d_col in NEIGHBOR_OFFSETS:
                n_row, n_col = c_row + d_row, c_col + d_col
                if (
                    0 <= n_row < rows_cells
                    and 0 <= n_col < cols_cells
                    and not maze_state[n_row, n_col]
                ):
                    unvisited.append((n_row, n_col))
            if not unvisited:
                self.memory.pop()
                continue
            n_row, n_col = self.rng.choice(unvisited)
            w_row, w_col = cell_to_matrix((c_row, c_col), self.anchor)
            t_row, t_col = cell_to_matrix((n_row, n_col), self.anchor)
            maze_map[(w_row + t_row) // 2, (w_col + t_col) // 2] = 0
            maze_map[t_row, t_col] = 0
            maze_state[n_row, n_col] = True
            self.memory.append((n_row, n_col))

        self.maze_map = maze_map
        self.maze_state = maze_state
        return maze_map
