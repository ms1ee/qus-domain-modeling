"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import MOVES, prepare_generation


class DFSGenerator:
    """Generates a perfect maze with a randomized depth-first search.

    Attributes:
        size: side length of the generated matrix.
        start_point: start coordinate in matrix space.
        maze_map: uint8 matrix (1 = wall, 0 = open).
        maze_state: visit status per logical cell.
        memory: stack of DFS states (cells currently on the search path).
        generation_time: seconds spent generating the last maze.
    """

    def __init__(self) -> None:
        self.size: Optional[int] = None
        self.start_point: Optional[List[int]] = None
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []
        self.generation_time: float = 0.0

    def generate(self, size, start_point=(0, 0), seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with keys maze_matrix, start_point, end_point, generation_time.
        Raises ValueError for invalid parameters.
        """
        layout = prepare_generation(size, start_point)
        rng = np.random.default_rng(seed)
        cells = layout.cells

        started = time.perf_counter()
        self.size = layout.size
        self.start_point = [layout.start_grid[0], layout.start_grid[1]]
        self.maze_map = np.ones((layout.size, layout.size), dtype=np.uint8)
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)

        s_row, s_col = layout.start_cell
        self.maze_state[s_row, s_col] = 1
        self.maze_map[layout.start_grid] = 0
        self.memory = [(s_row, s_col)]

        while self.memory:
            c_row, c_col = self.memory[-1]
            candidates = []
            for d_row, d_col in MOVES:
                n_row, n_col = c_row + d_row, c_col + d_col
                if 0 <= n_row < cells and 0 <= n_col < cells and self.maze_state[n_row, n_col] == 0:
                    candidates.append((d_row, d_col))
            if not candidates:
                self.memory.pop()
                continue
            d_row, d_col = candidates[int(rng.integers(len(candidates)))]
            n_row, n_col = c_row + d_row, c_col + d_col
            # Open the wall between the two cells, then the neighbour cell itself.
            self.maze_map[2 * c_row + 1 + d_row, 2 * c_col + 1 + d_col] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        self.generation_time = time.perf_counter() - started
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": list(self.start_point),
            "end_point": [layout.end_grid[0], layout.end_grid[1]],
            "generation_time": self.generation_time,
        }
