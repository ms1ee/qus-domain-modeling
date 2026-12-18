"""Prim-based maze generation using a per-cell status vector of depth 5."""

import time
from typing import Any, List, Optional

import numpy as np

from .common import (
    PATH_VALUE,
    WALL_VALUE,
    GenerationResult,
    default_endpoints,
    start_cell_from_point,
    validate_size,
)

# Direction index d -> (dr, dc). Wall status layer for direction d is d + 1.
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))  # top, right, bottom, left


class PrimGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    Attributes:
        visit_flags: flat list (row-major) of booleans, one per cell.
        wall_status: uint8 array of shape (size, size, 5). Layer 0 is the visit
            flag; layers 1-4 hold wall status (1 = wall present) for top, right,
            bottom and left.
        memory: frontier list of candidate edges ``(row, col, direction)``.
    """

    def __init__(self):
        self.visit_flags: List[bool] = []
        self.wall_status = None
        self.memory: List[tuple] = []
        self._cells = 0

    def generate(self, size: Any, start_point: Any = (0, 0),
                 seed: Optional[int] = None) -> GenerationResult:
        """Generate a maze of ``size`` cells per side starting at ``start_point``."""
        cells = validate_size(size)
        self._cells = cells
        start_r, start_c = start_cell_from_point(start_point, cells)
        rng = np.random.default_rng(seed)

        self.wall_status = np.zeros((cells, cells, 5), dtype=np.uint8)
        self.wall_status[:, :, 1:] = 1
        self.visit_flags = [False] * (cells * cells)
        self.memory = []

        t0 = time.perf_counter()
        self._visit(start_r, start_c)
        while self.memory:
            idx = int(rng.integers(len(self.memory)))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            r, c, d = self.memory.pop()
            dr, dc = DIRECTIONS[d]
            nr, nc = r + dr, c + dc
            if self._is_visited(nr, nc):
                continue
            self.wall_status[r, c, d + 1] = 0
            self.wall_status[nr, nc, (d + 2) % 4 + 1] = 0
            self._visit(nr, nc)
        elapsed = time.perf_counter() - t0

        maze = self.to_maze_matrix()
        start, end = default_endpoints(cells, [2 * start_r + 1, 2 * start_c + 1])
        return GenerationResult(
            maze_matrix=maze,
            generation_time=elapsed,
            start_point=start,
            end_point=end,
        )

    def to_maze_matrix(self) -> np.ndarray:
        """Convert the wall status array into a standard (2n+1)x(2n+1) maze."""
        cells = self._cells
        side = 2 * cells + 1
        maze = np.full((side, side), WALL_VALUE, dtype=np.uint8)
        for r in range(cells):
            for c in range(cells):
                maze[2 * r + 1, 2 * c + 1] = PATH_VALUE
                for d, (dr, dc) in enumerate(DIRECTIONS):
                    if self.wall_status[r, c, d + 1] == 0:
                        maze[2 * r + 1 + dr, 2 * c + 1 + dc] = PATH_VALUE
        return maze

    def _is_visited(self, r: int, c: int) -> bool:
        return bool(self.wall_status[r, c, 0])

    def _visit(self, r: int, c: int) -> None:
        cells = self._cells
        self.wall_status[r, c, 0] = 1
        self.visit_flags[r * cells + c] = True
        for d, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = r + dr, c + dc
            if 0 <= nr < cells and 0 <= nc < cells and not self._is_visited(nr, nc):
                self.memory.append((r, c, d))
