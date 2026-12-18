"""PRIM-based maze generator.

Cells sit on the odd-index lattice (start default [1, 1]). Each cell keeps a
wall-state vector [visited, north, south, west, east] (wall flags are 1 when
closed, 0 when opened). Frontier walls are stored in ``memory`` and picked at
random. Values in the output matrix: 0 = path, 1 = wall (dtype int32).
"""

from __future__ import annotations

import random
import time
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    lattice_last_index,
    normalize_size,
    parse_point,
    snap_to_lattice,
)


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm."""

    LATTICE_OFFSET = 1
    NAME = "prim"
    VISITED_INDEX = 0
    WALL_DEPTH = 5

    def __init__(self) -> None:
        self.wall_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int, int]] = []

    def _mark_visited(self, cell: Tuple[int, int], rows: int, cols: int) -> None:
        r, c = cell
        self.wall_state[r, c, self.VISITED_INDEX] = 1
        for i, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and self.wall_state[nr, nc, self.VISITED_INDEX] == 0:
                self.memory.append((r, c, i))

    def generate(self, size, start_point=None, seed=None) -> dict:
        """Generate a maze.

        Returns a dict with maze_matrix (int32), start_point, end_point and
        generation_time (seconds).
        """
        rows, cols = normalize_size(size)
        if start_point is None:
            start_point = [1, 1]
        start = parse_point(start_point, rows, cols, "start_point")
        start = snap_to_lattice(start, self.LATTICE_OFFSET, rows, cols)

        rng = random.Random(seed)
        t0 = time.perf_counter()

        # wall_state[r, c] = [visited, north, south, west, east]; 1 = closed wall
        self.wall_state = np.ones((rows, cols, self.WALL_DEPTH), dtype=np.int32)
        self.wall_state[:, :, self.VISITED_INDEX] = 0
        self.memory = []
        self._mark_visited(start, rows, cols)

        while self.memory:
            idx = rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            r, c, i = self.memory.pop()
            dr, dc = DIRECTIONS[i]
            nr, nc = r + 2 * dr, c + 2 * dc
            if self.wall_state[nr, nc, self.VISITED_INDEX]:
                continue
            self.wall_state[r, c, i + 1] = 0
            self.wall_state[nr, nc, (i ^ 1) + 1] = 0
            self._mark_visited((nr, nc), rows, cols)

        maze = np.ones((rows, cols), dtype=np.int32)
        for r in range(self.LATTICE_OFFSET, rows, 2):
            for c in range(self.LATTICE_OFFSET, cols, 2):
                maze[r, c] = 0
                for i, (dr, dc) in enumerate(DIRECTIONS):
                    if self.wall_state[r, c, i + 1] == 0:
                        maze[r + dr, c + dc] = 0

        elapsed = time.perf_counter() - t0
        end_r = lattice_last_index(rows, self.LATTICE_OFFSET)
        end_c = lattice_last_index(cols, self.LATTICE_OFFSET)
        return {
            "maze_matrix": maze,
            "start_point": [start[0], start[1]],
            "end_point": [end_r, end_c],
            "generation_time": elapsed,
        }
