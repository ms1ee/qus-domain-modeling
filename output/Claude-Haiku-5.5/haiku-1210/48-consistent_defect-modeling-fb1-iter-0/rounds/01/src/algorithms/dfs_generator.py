"""Depth-first (recursive backtracker) maze generator.

Cells sit on the even-index lattice (start default [0, 0]); odd indices hold
the walls between cells. Values: 0 = path, 1 = wall.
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


class DFSGenerator:
    """Generates acyclic, fully connected mazes with randomized DFS."""

    LATTICE_OFFSET = 0
    NAME = "dfs"

    def __init__(self) -> None:
        self.memory: List[Tuple[int, int]] = []
        self.maze_state: Optional[np.ndarray] = None

    def generate(self, size, start_point=None, seed=None) -> dict:
        """Generate a maze.

        Returns a dict with maze_matrix (uint8), start_point, end_point and
        generation_time (seconds).
        """
        rows, cols = normalize_size(size)
        if start_point is None:
            start_point = [0, 0]
        start = parse_point(start_point, rows, cols, "start_point")
        start = snap_to_lattice(start, self.LATTICE_OFFSET, rows, cols)

        rng = random.Random(seed)
        t0 = time.perf_counter()

        maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=bool)
        self.memory = [start]
        maze_map[start] = 0
        self.maze_state[start] = True

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 0 <= nr < rows and 0 <= nc < cols and not self.maze_state[nr, nc]:
                    options.append((nr, nc, dr, dc))
            if not options:
                self.memory.pop()  # backtrack
                continue
            nr, nc, dr, dc = rng.choice(options)
            maze_map[r + dr, c + dc] = 0
            maze_map[nr, nc] = 0
            self.maze_state[nr, nc] = True
            self.memory.append((nr, nc))

        elapsed = time.perf_counter() - t0
        end_r = lattice_last_index(rows, self.LATTICE_OFFSET)
        end_c = lattice_last_index(cols, self.LATTICE_OFFSET)
        return {
            "maze_matrix": maze_map,
            "start_point": [start[0], start[1]],
            "end_point": [end_r, end_c],
            "generation_time": elapsed,
        }
