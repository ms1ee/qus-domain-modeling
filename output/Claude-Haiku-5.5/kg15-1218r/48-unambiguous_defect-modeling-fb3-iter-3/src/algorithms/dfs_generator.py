"""Depth-first (recursive backtracker) maze generation."""

import time
from typing import Any, Optional

import numpy as np

from .common import (
    PATH_VALUE,
    WALL_VALUE,
    GenerationResult,
    default_endpoints,
    start_cell_from_point,
    validate_size,
)

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generate perfect mazes with an iterative DFS using an explicit memory stack.

    Attributes:
        maze_map: uint8 matrix of shape (2*size+1, 2*size+1); 1 = wall, 0 = path.
        maze_state: uint8 matrix of shape (size, size); 1 = cell visited.
        memory: stack of visited cells used for backtracking.
    """

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size: Any, start_point: Any = (0, 0),
                 seed: Optional[int] = None) -> GenerationResult:
        """Generate a maze of ``size`` cells per side starting at ``start_point``."""
        cells = validate_size(size)
        start_r, start_c = start_cell_from_point(start_point, cells)
        rng = np.random.default_rng(seed)
        side = 2 * cells + 1

        self.maze_map = np.full((side, side), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)
        self.memory = []

        t0 = time.perf_counter()
        self._open_cell(start_r, start_c)
        self.memory.append((start_r, start_c))

        while self.memory:
            r, c = self.memory[-1]
            unvisited = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < cells and 0 <= nc < cells and self.maze_state[nr, nc] == 0:
                    unvisited.append((nr, nc))
            if not unvisited:
                self.memory.pop()
                continue
            nr, nc = unvisited[int(rng.integers(len(unvisited)))]
            self._open_cell(nr, nc)
            self.maze_map[r + nr + 1, c + nc + 1] = PATH_VALUE  # passage between cells
            self.memory.append((nr, nc))
        elapsed = time.perf_counter() - t0

        start, end = default_endpoints(cells, [2 * start_r + 1, 2 * start_c + 1])
        return GenerationResult(
            maze_matrix=self.maze_map.copy(),
            generation_time=elapsed,
            start_point=start,
            end_point=end,
        )

    def _open_cell(self, r: int, c: int) -> None:
        self.maze_state[r, c] = 1
        self.maze_map[2 * r + 1, 2 * c + 1] = PATH_VALUE
