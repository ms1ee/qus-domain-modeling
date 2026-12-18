"""Depth-first search (recursive backtracker) maze generator."""

from __future__ import annotations

import time
from typing import Optional

import numpy as np

from algorithms.common import (
    GenerationResult,
    generation_end_cell,
    resolve_generation_start,
    validate_size,
)
from config import CELL_STEP, OPEN_VALUE, WALL_VALUE


class DFSGenerator:
    """Generate perfect mazes with an explicit DFS memory stack.

    Attributes:
        maze_map: uint8 matrix of the maze (0 = open, 1 = wall).
        maze_state: boolean matrix recording visited cells.
        memory: stack of visited cells used for backtracking.
    """

    algorithm_name = "dfs"

    def __init__(self, rng: Optional[np.random.Generator] = None):
        self.rng = rng if rng is not None else np.random.default_rng()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: list = []

    def generate(self, size, start_point=None) -> GenerationResult:
        """Generate a maze of the given (rows, cols) size.

        Args:
            size: (rows, cols) maze dimensions.
            start_point: [row, col] starting cell; defaults to [0, 0].

        Raises:
            ValueError / TypeError for invalid size or start point.
        """
        rows, cols = validate_size(size)
        start = resolve_generation_start(start_point, rows, cols)
        began = time.perf_counter()

        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=bool)
        self.maze_state[start] = True
        self.maze_map[start] = OPEN_VALUE
        self.memory = [start]

        while self.memory:
            r, c = self.memory[-1]
            candidates = []
            for dr, dc in ((-CELL_STEP, 0), (CELL_STEP, 0), (0, -CELL_STEP), (0, CELL_STEP)):
                tr, tc = r + dr, c + dc
                if 0 <= tr < rows and 0 <= tc < cols and not self.maze_state[tr, tc]:
                    candidates.append((tr, tc))
            if not candidates:
                self.memory.pop()
                continue
            tr, tc = candidates[int(self.rng.integers(len(candidates)))]
            self.maze_map[(r + tr) // 2, (c + tc) // 2] = OPEN_VALUE
            self.maze_map[tr, tc] = OPEN_VALUE
            self.maze_state[tr, tc] = True
            self.memory.append((tr, tc))

        elapsed = time.perf_counter() - began
        end = generation_end_cell(rows, cols)
        return GenerationResult(
            maze_matrix=self.maze_map.copy(),
            generation_time=elapsed,
            start_point=[int(start[0]), int(start[1])],
            end_point=[int(end[0]), int(end[1])],
        )
