"""Randomized Prim maze generation using per-cell wall status vectors."""

import random

import numpy as np

from config import DIRECTIONS

# Index of the opposite wall for each direction (N<->S, W<->E).
OPPOSITE = (1, 0, 3, 2)


class PrimGenerator:
    """Generates a perfect maze with randomized Prim's algorithm.

    wall_status_matrix: rows x cols nested list. Each cell is the vector
        [visited, north_wall, south_wall, west_wall, east_wall] where
        visited is a bool and each wall flag is True while the wall stands.
    memory: list of opened walls as (row, col, direction_index).
    """

    def __init__(self, rows, cols, rng=None):
        if rows < 1 or cols < 1:
            raise ValueError("rows and cols must be positive, got %s x %s" % (rows, cols))
        self.rows = int(rows)
        self.cols = int(cols)
        self._rng = rng if rng is not None else random.Random()
        self.wall_status_matrix = [
            [[False, True, True, True, True] for _ in range(self.cols)]
            for _ in range(self.rows)
        ]
        self.memory = []

    def _in_bounds(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.cols

    def _add_frontier(self, frontier, row, col):
        for index, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = row + d_row, col + d_col
            if self._in_bounds(n_row, n_col) and not self.wall_status_matrix[n_row][n_col][0]:
                frontier.append((row, col, index))

    def generate(self, start_cell=(0, 0)):
        """Build the maze from ``start_cell``; returns numpy.ndarray(int32)."""
        start_row, start_col = int(start_cell[0]), int(start_cell[1])
        if not self._in_bounds(start_row, start_col):
            raise ValueError("start cell %s is out of range" % [start_row, start_col])

        self.wall_status_matrix[start_row][start_col][0] = True
        frontier = []
        self._add_frontier(frontier, start_row, start_col)

        while frontier:
            index = self._rng.randrange(len(frontier))
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            row, col, direction = frontier.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_row, n_col = row + d_row, col + d_col
            if self.wall_status_matrix[n_row][n_col][0]:
                continue
            self.wall_status_matrix[row][col][1 + direction] = False
            self.wall_status_matrix[n_row][n_col][1 + OPPOSITE[direction]] = False
            self.memory.append((row, col, direction))
            self.wall_status_matrix[n_row][n_col][0] = True
            self._add_frontier(frontier, n_row, n_col)

        return self._to_matrix()

    def _to_matrix(self):
        maze = np.ones((2 * self.rows + 1, 2 * self.cols + 1), dtype=np.int32)
        for row in range(self.rows):
            for col in range(self.cols):
                cell = self.wall_status_matrix[row][col]
                maze[2 * row + 1, 2 * col + 1] = 0
                for index, (d_row, d_col) in enumerate(DIRECTIONS):
                    if not cell[1 + index]:
                        maze[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
        return maze
