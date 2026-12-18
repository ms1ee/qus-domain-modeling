"""Randomized Prim's maze generation."""

import random

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates a perfect maze on a cell grid using randomized Prim's algorithm.

    Attributes:
        visit_flags: bool matrix of shape (rows, cols); True once a cell is part of the maze.
        wall_statuses: bool array of shape (rows, cols, 4); True means the wall on that
            side (up, down, left, right) of the cell is still standing.
        memory: list of opened walls, each as (row, col, neighbor_row, neighbor_col).
    """

    def __init__(self, rows, cols, rng=None):
        self.rows = rows
        self.cols = cols
        self.rng = rng if rng is not None else random.Random()
        self.visit_flags = np.zeros((rows, cols), dtype=bool)
        self.wall_statuses = np.ones((rows, cols, 4), dtype=bool)
        self.memory = []

    def _add_frontier(self, row, col, frontier):
        for direction, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < self.rows and 0 <= n_col < self.cols and not self.visit_flags[n_row, n_col]:
                frontier.append((row, col, direction))

    def generate(self, start_cell):
        """Carve a maze starting from the given cell (cell coordinates).

        Returns:
            numpy.ndarray (uint8) maze matrix with values 0 and 1.
        """
        start_row, start_col = start_cell
        self.visit_flags[start_row, start_col] = True
        self.memory = []
        frontier = []
        self._add_frontier(start_row, start_col, frontier)

        while frontier:
            index = self.rng.randrange(len(frontier))
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            row, col, direction = frontier.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_row, n_col = row + d_row, col + d_col
            if self.visit_flags[n_row, n_col]:
                continue
            self.wall_statuses[row, col, direction] = False
            self.wall_statuses[n_row, n_col, direction ^ 1] = False
            self.visit_flags[n_row, n_col] = True
            self.memory.append((row, col, n_row, n_col))
            self._add_frontier(n_row, n_col, frontier)

        return self._build_matrix()

    def _build_matrix(self):
        maze = np.ones((2 * self.rows + 1, 2 * self.cols + 1), dtype=np.uint8)
        for row in range(self.rows):
            for col in range(self.cols):
                maze[2 * row + 1, 2 * col + 1] = 0
                for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                    n_row, n_col = row + d_row, col + d_col
                    if not (0 <= n_row < self.rows and 0 <= n_col < self.cols):
                        continue
                    if not self.wall_statuses[row, col, direction]:
                        maze[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
        return maze
