"""Prim's algorithm based maze generation."""

import random

import numpy as np

from algorithms.base import check_cell_in_range, validate_size
from config import DIRECTIONS, PATH_VALUE, WALL_VALUE

WALL_NORTH, WALL_SOUTH, WALL_WEST, WALL_EAST = 0, 1, 2, 3
_DIRECTION_TO_WALL = {(-1, 0): WALL_NORTH, (1, 0): WALL_SOUTH, (0, -1): WALL_WEST, (0, 1): WALL_EAST}
_OPPOSITE_WALL = {WALL_NORTH: WALL_SOUTH, WALL_SOUTH: WALL_NORTH, WALL_WEST: WALL_EAST, WALL_EAST: WALL_WEST}


class PrimGenerator:
    """Generates perfect mazes with Prim's randomized minimum-spanning-tree algorithm.

    Attributes:
        wall_vector (numpy.ndarray): shape (n, n, 5), uint8. Channel 0 is the visit flag,
            channels 1..4 are the north, south, west, east wall statuses (1 = wall).
        visit_flags (numpy.ndarray): view of channel 0, shape (n, n).
        wall_status (numpy.ndarray): view of channels 1..4, shape (n, n, 4).
        memory (list): frontier edges (row, col, n_row, n_col) still to be considered.
    """

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.size = 0
        self.wall_vector = None
        self.visit_flags = None
        self.wall_status = None
        self.memory = []

    def generate(self, size, start_point=None):
        """Generate a maze.

        Args:
            size: number of cells per side (positive int).
            start_point: [row, col] starting cell in cell space, default [0, 0].

        Returns:
            numpy.ndarray: uint8 maze matrix with values 0 and 1.
        """
        n = validate_size(size)
        if start_point is None:
            start_point = [0, 0]
        s_row, s_col = check_cell_in_range(start_point, n, "start_point")

        self.size = n
        self.wall_vector = np.zeros((n, n, 5), dtype=np.uint8)
        self.wall_vector[:, :, 1:] = 1
        self.visit_flags = self.wall_vector[:, :, 0]
        self.wall_status = self.wall_vector[:, :, 1:]
        self.memory = []

        self._mark_visited(s_row, s_col)
        while self.memory:
            idx = self._rng.randrange(len(self.memory))
            row, col, n_row, n_col = self.memory[idx]
            self.memory[idx] = self.memory[-1]
            self.memory.pop()
            if self.visit_flags[n_row, n_col]:
                continue
            self._carve(row, col, n_row, n_col)
            self._mark_visited(n_row, n_col)

        return self._to_maze_matrix()

    def _mark_visited(self, row, col):
        """Mark a cell visited and add its edges to unvisited neighbours to memory."""
        self.visit_flags[row, col] = 1
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < self.size and 0 <= n_col < self.size and not self.visit_flags[n_row, n_col]:
                self.memory.append((row, col, n_row, n_col))

    def _carve(self, row, col, n_row, n_col):
        """Remove the wall between two adjacent cells on both sides."""
        d_row, d_col = n_row - row, n_col - col
        wall = _DIRECTION_TO_WALL[(d_row, d_col)]
        self.wall_status[row, col, wall] = 0
        self.wall_status[n_row, n_col, _OPPOSITE_WALL[wall]] = 0

    def _to_maze_matrix(self):
        """Convert the per-cell wall status into a (2n+1)x(2n+1) maze matrix."""
        n = self.size
        maze = np.full((2 * n + 1, 2 * n + 1), WALL_VALUE, dtype=np.uint8)
        for row in range(n):
            for col in range(n):
                maze[2 * row + 1, 2 * col + 1] = PATH_VALUE
                if self.wall_status[row, col, WALL_EAST] == 0:
                    maze[2 * row + 1, 2 * col + 2] = PATH_VALUE
                if self.wall_status[row, col, WALL_SOUTH] == 0:
                    maze[2 * row + 2, 2 * col + 1] = PATH_VALUE
        return maze
