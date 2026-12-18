"""Prim's algorithm maze generation."""

import random

import numpy as np

from utils.grid_utils import validate_cell_point, validate_size

# Direction order: index 0..3 = North, East, South, West
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))
OPPOSITE = {0: 2, 1: 3, 2: 0, 3: 1}


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm.

    Each cell is described by a depth-5 vector:
        index 0      -> visit flag (1 = visited)
        index 1..4   -> wall status N, E, S, W (1 = wall present)

    Attributes:
        cell_vectors: size x size x 5 uint8 array holding the vectors above.
        visit_flags: size x size view of the visit flags.
        wall_status_matrix: size x size x 4 view of the wall statuses.
        memory: List of carved passages (r, c, nr, nc) used as generation record.
    """

    name = "prim"

    def __init__(self, size, start_point=(0, 0), seed=None):
        self.size = validate_size(size)
        self.start_point = validate_cell_point(start_point, self.size, "start_point")
        self.rng = random.Random(seed)
        self.cell_vectors = np.ones((self.size, self.size, 5), dtype=np.uint8)
        self.cell_vectors[:, :, 0] = 0
        self.memory = []

    @property
    def visit_flags(self):
        return self.cell_vectors[:, :, 0]

    @property
    def wall_status_matrix(self):
        return self.cell_vectors[:, :, 1:]

    def generate(self):
        """Run Prim's algorithm and return the converted maze matrix."""
        n = self.size
        sr, sc = self.start_point
        self.visit_flags[sr, sc] = 1
        self.memory = []
        frontier = []
        self._push_frontier(sr, sc, frontier)
        while frontier:
            idx = self.rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            r, c, d = frontier.pop()
            dr, dc = DIRECTIONS[d]
            nr, nc = r + dr, c + dc
            if self.visit_flags[nr, nc]:
                continue
            self.wall_status_matrix[r, c, d] = 0
            self.wall_status_matrix[nr, nc, OPPOSITE[d]] = 0
            self.visit_flags[nr, nc] = 1
            self.memory.append((r, c, nr, nc))
            self._push_frontier(nr, nc, frontier)
        return self._to_maze_matrix()

    def _push_frontier(self, r, c, frontier):
        n = self.size
        for d, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = r + dr, c + dc
            if 0 <= nr < n and 0 <= nc < n and not self.visit_flags[nr, nc]:
                frontier.append((r, c, d))

    def _to_maze_matrix(self):
        """Convert the cell wall-status vectors into a (2n+1)x(2n+1) 0/1 maze."""
        n = self.size
        side = 2 * n + 1
        maze = np.ones((side, side), dtype=np.uint8)
        for r in range(n):
            for c in range(n):
                maze[2 * r + 1, 2 * c + 1] = 0
                walls = self.wall_status_matrix[r, c]
                for d, (dr, dc) in enumerate(DIRECTIONS):
                    if not walls[d]:
                        maze[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
        return maze
