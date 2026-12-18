"""Depth-first (recursive backtracker) maze generation."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.generation_setup import cell_origin, prepare_generation
from utils.grid_utils import (
    DIRECTIONS,
    OPEN,
    farthest_cell,
)


class DFSGenerator:
    """Generates a perfect maze using randomized depth-first search.

    Attributes:
        size: side length of the returned maze matrix.
        cells: number of cells per side.
        start_cell: starting cell index (cell containing the start point).
        maze_map: matrix of shape (size, size); 0 = path, 1 = wall.
        maze_state: visit status per cell (cells x cells).
        memory: DFS stack recording the current states.
    """

    def __init__(self, size: Any, start_point: Any = None, seed: Optional[int] = None) -> None:
        self.size, self.cells, self.start_cell = prepare_generation(size, start_point)
        self.rng = random.Random(seed)
        self.maze_map = np.ones((self.size, self.size), dtype=np.uint8)
        self.maze_state = np.zeros((self.cells, self.cells), dtype=np.uint8)
        self.memory: List[Tuple[int, int]] = []
        self.generation_time = 0.0

    def generate(self) -> Dict[str, Any]:
        """Generate the maze and return matrix, endpoints and generation time."""
        started = time.perf_counter()
        n = self.cells
        self.maze_map = np.ones((self.size, self.size), dtype=np.uint8)
        self.maze_state = np.zeros((n, n), dtype=np.uint8)

        r0, c0 = self.start_cell
        self.maze_state[r0, c0] = 1
        self.memory = [(r0, c0)]
        while self.memory:
            row, col = self.memory[-1]
            unvisited = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < n and 0 <= n_col < n and not self.maze_state[n_row, n_col]:
                    unvisited.append((n_row, n_col))
            if not unvisited:
                self.memory.pop()
                continue
            n_row, n_col = self.rng.choice(unvisited)
            # Passage between cell (row, col) and (n_row, n_col) sits midway.
            self.maze_map[2 * row + (n_row - row), 2 * col + (n_col - col)] = OPEN
            self.maze_map[2 * n_row, 2 * n_col] = OPEN
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        start_matrix = cell_origin(r0, c0)
        end_matrix = farthest_cell(self.maze_map, start_matrix)
        self.generation_time = time.perf_counter() - started
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": [start_matrix[0], start_matrix[1]],
            "end_point": [end_matrix[0], end_matrix[1]],
            "generation_time": self.generation_time,
        }
