"""Prim's algorithm maze generation."""

import random

import numpy as np

WALL_NORTH, WALL_SOUTH, WALL_WEST, WALL_EAST = 1, 2, 3, 4
VECTOR_DEPTH = 5
STEPS = {WALL_NORTH: (-1, 0), WALL_SOUTH: (1, 0), WALL_WEST: (0, -1), WALL_EAST: (0, 1)}
OPPOSITE = {WALL_NORTH: WALL_SOUTH, WALL_SOUTH: WALL_NORTH,
            WALL_WEST: WALL_EAST, WALL_EAST: WALL_WEST}


class PrimGenerator:
    """Generates a perfect maze using Prim's randomized algorithm.

    Each cell carries a vector of depth 5:
      index 0 -> visit flag
      index 1..4 -> wall status (north, south, west, east; 1 = wall present)
    """

    algorithm_name = "prim"

    def __init__(self, cell_rows, cell_cols, rng=None):
        if cell_rows < 1 or cell_cols < 1:
            raise ValueError("cell_rows and cell_cols must be at least 1")
        self.cell_rows = cell_rows
        self.cell_cols = cell_cols
        self.cell_vectors = np.ones((cell_rows, cell_cols, VECTOR_DEPTH), dtype=np.uint8)
        self.cell_vectors[:, :, 0] = 0
        # memory: frontier list of (row, col, direction) wall candidates
        self.memory = []
        self._rng = rng if rng is not None else random.Random()

    @property
    def visit_flags(self):
        """Visit flags matrix (cell_rows x cell_cols)."""
        return self.cell_vectors[:, :, 0]

    @property
    def wall_status_matrix(self):
        """Wall status matrix (cell_rows x cell_cols x 4)."""
        return self.cell_vectors[:, :, 1:]

    def _mark_visited(self, r, c):
        self.cell_vectors[r, c, 0] = 1

    def _add_frontier(self, r, c, frontier):
        for direction, (dr, dc) in STEPS.items():
            nr, nc = r + dr, c + dc
            if (0 <= nr < self.cell_rows and 0 <= nc < self.cell_cols
                    and not self.visit_flags[nr, nc]):
                frontier.append((r, c, direction))

    def generate(self, start_cell=(0, 0)):
        """Carve the maze from start_cell and return the standard maze matrix."""
        sr, sc = int(start_cell[0]), int(start_cell[1])
        if not (0 <= sr < self.cell_rows and 0 <= sc < self.cell_cols):
            raise ValueError("start_cell is out of bounds")

        self._mark_visited(sr, sc)
        frontier = []
        self.memory = frontier
        self._add_frontier(sr, sc, frontier)

        while frontier:
            idx = self._rng.randrange(len(frontier))
            r, c, direction = frontier[idx]
            frontier[idx] = frontier[-1]
            frontier.pop()
            dr, dc = STEPS[direction]
            nr, nc = r + dr, c + dc
            if self.visit_flags[nr, nc]:
                continue
            # open the wall between (r, c) and the unvisited (nr, nc)
            self.cell_vectors[r, c, direction] = 0
            self.cell_vectors[nr, nc, OPPOSITE[direction]] = 0
            self._mark_visited(nr, nc)
            self._add_frontier(nr, nc, frontier)

        return self.to_maze_matrix()

    def to_maze_matrix(self):
        """Convert the wall status vectors into a standard 0/1 maze matrix."""
        rows, cols = self.cell_rows, self.cell_cols
        matrix = np.ones((2 * rows - 1, 2 * cols - 1), dtype=np.uint8)
        for r in range(rows):
            for c in range(cols):
                matrix[2 * r, 2 * c] = 0
                if r + 1 < rows and self.cell_vectors[r, c, WALL_SOUTH] == 0:
                    matrix[2 * r + 1, 2 * c] = 0
                if c + 1 < cols and self.cell_vectors[r, c, WALL_EAST] == 0:
                    matrix[2 * r, 2 * c + 1] = 0
        return matrix
