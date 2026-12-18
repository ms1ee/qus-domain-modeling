"""Depth-first search (recursive backtracker) maze generation."""

from __future__ import annotations

import numpy as np

from algorithms.base import DIRECTIONS, BaseGenerator


class DFSGenerator(BaseGenerator):
    """Generate mazes by randomized depth-first expansion over cells.

    Attributes:
        maze_map: uint8 matrix of the maze (1 wall, 0 path).
        maze_state: bool matrix recording visited cells.
        memory: stack of DFS states (cells currently on the search path).
    """

    algorithm_name = "dfs"

    def __init__(self, rng=None):
        super().__init__(rng)
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def _carve(self, rows, cols, start) -> np.ndarray:
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=bool)
        sr, sc = start
        self.maze_state[sr, sc] = True
        self.maze_map[sr, sc] = 0
        self.memory = [(sr, sc)]

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 0 <= nr < rows and 0 <= nc < cols and not self.maze_state[nr, nc]:
                    options.append((nr, nc, dr, dc))
            if not options:
                self.memory.pop()
                continue
            nr, nc, dr, dc = self.rng.choice(options)
            self.maze_state[nr, nc] = True
            self.maze_map[nr, nc] = 0
            self.maze_map[r + dr, c + dc] = 0
            self.memory.append((nr, nc))
        return self.maze_map.copy()
