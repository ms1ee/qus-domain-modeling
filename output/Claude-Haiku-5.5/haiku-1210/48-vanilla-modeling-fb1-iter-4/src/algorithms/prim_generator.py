"""Randomised Prim's algorithm maze generation.

Each cell has a visit flag. The frontier ("wall vector") holds candidate walls
(from_cell -> to_cell). A random candidate is taken; if its target is unvisited
the wall is opened and the target joins the maze. Opened walls are recorded in
`memory`. The wall-status matrix uses 0 for path and 1 for wall.
"""

import random

import numpy as np

from algorithms._common import validate_cell, validate_dimensions


class PrimGenerator:
    """Generates an acyclic, connected maze using randomised Prim's algorithm."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.wall_vector = []
        self.visit_flags = None
        self.wall_status = None
        self.memory = []

    def generate(self, rows, cols, start_cell=(0, 0)):
        """Generate a maze and return the uint8 maze matrix."""
        rows, cols = validate_dimensions(rows, cols)
        start_cell = (int(start_cell[0]), int(start_cell[1]))
        validate_cell(start_cell, rows, cols)

        self.visit_flags = np.zeros((rows, cols), dtype=bool)
        self.wall_status = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
        self.wall_vector = []
        self.memory = []

        self._visit(start_cell[0], start_cell[1], rows, cols)

        while self.wall_vector:
            idx = self._rng.randrange(len(self.wall_vector))
            # Swap-remove for O(1) deletion.
            self.wall_vector[idx], self.wall_vector[-1] = (
                self.wall_vector[-1],
                self.wall_vector[idx],
            )
            fr, fc, tr, tc = self.wall_vector.pop()
            if self.visit_flags[tr, tc]:
                continue
            self.memory.append((fr, fc, tr, tc))
            # Open the wall between the two cells.
            self.wall_status[2 * fr + 1 + (tr - fr), 2 * fc + 1 + (tc - fc)] = 0
            self._visit(tr, tc, rows, cols)

        return self.wall_status.copy()

    def _visit(self, r, c, rows, cols):
        """Mark a cell visited and add its walls leading to unvisited cells."""
        self.visit_flags[r, c] = True
        self.wall_status[2 * r + 1, 2 * c + 1] = 0
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not self.visit_flags[nr, nc]:
                self.wall_vector.append((r, c, nr, nc))
