"""Prim's algorithm maze generation on a lattice of cells."""

import random

import numpy as np

from algorithms.common import OPEN, WALL, carve_connection, lattice_anchor, lattice_end

LATTICE_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


class PrimGenerator:
    """Generates perfect mazes by growing a tree through random frontier walls.

    Attributes:
        memory: list of candidate walls as (origin, target) lattice pairs.
        wall_status: matrix of wall statuses (1 = wall, 0 = open).
        visited: visit flags for lattice cells.
    """

    algorithm_name = "prim"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.wall_status = None
        self.visited = None

    def generate(self, rows, cols, start_point=(0, 0)):
        """Generate a maze.

        Returns:
            tuple: (maze_matrix, start_point, end_point) where maze_matrix is a
            uint8 numpy array and the points are [row, column] lists.
        """
        self.wall_status = np.full((rows, cols), WALL, dtype=np.uint8)
        self.visited = np.zeros((rows, cols), dtype=bool)
        start = (int(start_point[0]), int(start_point[1]))
        anchor = lattice_anchor(start)
        self.memory = []
        self._visit(anchor, rows, cols)

        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            origin, target = self.memory.pop()
            if self.visited[target]:
                continue
            w_row = (origin[0] + target[0]) // 2
            w_col = (origin[1] + target[1]) // 2
            self.wall_status[w_row, w_col] = OPEN
            self._visit(target, rows, cols)

        carve_connection(self.wall_status, start, anchor)
        end = lattice_end(rows, cols)
        return self.wall_status.copy(), [start[0], start[1]], [end[0], end[1]]

    def _visit(self, node, rows, cols):
        """Mark a lattice cell as visited and record its frontier walls."""
        self.visited[node] = True
        self.wall_status[node] = OPEN
        for d_row, d_col in LATTICE_STEPS:
            n_row, n_col = node[0] + d_row, node[1] + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and not self.visited[n_row, n_col]:
                self.memory.append((node, (n_row, n_col)))
