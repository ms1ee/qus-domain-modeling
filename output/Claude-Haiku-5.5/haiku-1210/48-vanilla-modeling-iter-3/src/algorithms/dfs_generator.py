"""Depth-first-search maze generation (recursive backtracker, iterative)."""

import random
from typing import Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS


class DFSGenerator:
    """Generates perfect mazes with a DFS random walk over passage nodes."""

    def __init__(self, rows: int, cols: int, rng: Optional[random.Random] = None) -> None:
        self.rows = rows
        self.cols = cols
        self.rng = rng if rng is not None else random.Random()
        # maze_map: 1 = wall, 0 = path.
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        # maze_state: 0 = unvisited node, 1 = visited node.
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        # memory: DFS stack of visited nodes awaiting expansion.
        self.memory: list = []

    def generate(self, start_point: Tuple[int, int]) -> np.ndarray:
        """Generate a maze starting from a passage node (even coordinates)."""
        sr, sc = int(start_point[0]), int(start_point[1])
        self.maze_map.fill(1)
        self.maze_state.fill(0)
        self.memory = []

        self.maze_state[sr, sc] = 1
        self.maze_map[sr, sc] = 0
        self.memory.append((sr, sc))

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols and self.maze_state[nr, nc] == 0:
                    options.append((dr, dc, nr, nc))
            if not options:
                self.memory.pop()
                continue
            dr, dc, nr, nc = self.rng.choice(options)
            # Open the wall between the current node and the chosen neighbour.
            self.maze_map[r + dr, c + dc] = 0
            self.maze_map[nr, nc] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))

        return self.maze_map.copy()
