"""Depth-first search (recursive backtracker) maze generation.

The generator works on a grid of cells. The output matrix has shape
(2*rows+1, 2*cols+1): cells live at odd coordinates, passages/walls at even
ones. Output values: 0 for path, 1 for wall.
"""

import random

import numpy as np

from algorithms._common import validate_cell, validate_dimensions


class DFSGenerator:
    """Generates an acyclic, connected maze using iterative DFS."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, rows, cols, start_cell=(0, 0)):
        """Generate a maze and return the uint8 maze matrix."""
        rows, cols = validate_dimensions(rows, cols)
        start_cell = (int(start_cell[0]), int(start_cell[1]))
        validate_cell(start_cell, rows, cols)

        # Full wall-filled map and cell visit-state matrix.
        self.maze_map = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.memory = []

        sr, sc = start_cell
        self.maze_state[sr, sc] = 1
        self.maze_map[2 * sr + 1, 2 * sc + 1] = 0
        self.memory.append((sr, sc))

        while self.memory:
            r, c = self.memory[-1]
            candidates = []
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and self.maze_state[nr, nc] == 0:
                    candidates.append((nr, nc, dr, dc))
            if not candidates:
                # Dead end: backtrack.
                self.memory.pop()
                continue
            nr, nc, dr, dc = self._rng.choice(candidates)
            self.maze_state[nr, nc] = 1
            # Open the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
            self.maze_map[2 * nr + 1, 2 * nc + 1] = 0
            self.memory.append((nr, nc))

        return self.maze_map.copy()
