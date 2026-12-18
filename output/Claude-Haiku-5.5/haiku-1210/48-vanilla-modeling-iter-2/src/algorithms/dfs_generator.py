"""Depth-first (recursive backtracker) maze generation."""

import random
import time
from typing import Dict, List, Optional

import numpy as np

from algorithms.common import (
    end_point_for,
    normalize_size,
    prepare_start_point,
    validate_size,
)


class DFSGenerator:
    """Generates a perfect (acyclic, connected) maze using randomized DFS.

    The matrix is built on an odd-sized lattice: cells live at odd indices and
    walls between cells at even/odd mixed indices. Even requested sizes are
    rounded up to the next odd value so the lattice is complete.
    """

    def __init__(self, size, start_point: Optional[List[int]] = None,
                 rng: Optional[random.Random] = None) -> None:
        self.size: int = normalize_size(validate_size(size))
        self.start_point: List[int] = prepare_start_point(start_point, self.size)
        self.rng: random.Random = rng if rng is not None else random.Random()
        self.maze_map: np.ndarray = np.ones((self.size, self.size), dtype=np.uint8)
        self.maze_state: np.ndarray = np.zeros((self.size, self.size), dtype=np.uint8)
        self.memory: List[tuple] = []

    def generate(self) -> Dict:
        """Run the DFS generation and return matrix, timing and endpoints."""
        t0 = time.perf_counter()
        n = self.size
        self.maze_map.fill(1)
        self.maze_state.fill(0)

        sr, sc = self.start_point
        self.maze_map[sr, sc] = 0
        self.maze_state[sr, sc] = 1
        self.memory = [(sr, sc)]

        offsets = ((-2, 0), (2, 0), (0, -2), (0, 2))
        while self.memory:
            cr, cc = self.memory[-1]
            candidates = []
            for dr, dc in offsets:
                nr, nc = cr + dr, cc + dc
                if 1 <= nr <= n - 2 and 1 <= nc <= n - 2 and self.maze_state[nr, nc] == 0:
                    candidates.append((nr, nc))
            if candidates:
                nr, nc = self.rng.choice(candidates)
                self.maze_map[(cr + nr) // 2, (cc + nc) // 2] = 0
                self.maze_map[nr, nc] = 0
                self.maze_state[nr, nc] = 1
                self.memory.append((nr, nc))
            else:
                self.memory.pop()

        elapsed = time.perf_counter() - t0
        return {
            "maze_matrix": self.maze_map.copy(),
            "generation_time": elapsed,
            "start_point": [int(sr), int(sc)],
            "end_point": end_point_for(n),
        }
