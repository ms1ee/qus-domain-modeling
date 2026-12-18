"""Prim's algorithm maze generation.

Every cell carries a vector of depth 5:
    [visited flag, north wall, south wall, west wall, east wall]
where a wall flag of 1 means the wall is closed. Frontier walls are kept in a
list; a random frontier wall is chosen each step and, if it leads to an
unvisited cell, it is opened. `memory` records the order cells were added.
Finally the wall status grid is converted into the standard maze matrix.
"""

import random

import numpy as np

from config import PATH_VALUE, WALL_VALUE

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
CHANNEL = {(-1, 0): 1, (1, 0): 2, (0, -1): 3, (0, 1): 4}
OPPOSITE = {(-1, 0): (1, 0), (1, 0): (-1, 0), (0, -1): (0, 1), (0, 1): (0, -1)}
VECTOR_DEPTH = 5


class PrimGenerator:
    """Generates perfect mazes with Prim's randomized algorithm."""

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.wall_status = None
        self.memory = []

    def generate(self, rows, cols, start_cell):
        """Generate a maze of shape (rows, cols).

        Args:
            rows: Odd number of matrix rows (>= 3).
            cols: Odd number of matrix columns (>= 3).
            start_cell: Odd (row, col) matrix coordinate of the start cell.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).
        """
        cell_rows = (rows - 1) // 2
        cell_cols = (cols - 1) // 2
        self.wall_status = np.zeros((cell_rows, cell_cols, VECTOR_DEPTH), dtype=np.uint8)
        self.wall_status[:, :, 1:] = 1

        start_i = (start_cell[0] - 1) // 2
        start_j = (start_cell[1] - 1) // 2
        self.wall_status[start_i, start_j, 0] = 1
        self.memory = [(start_i, start_j)]

        frontier = []
        self._add_frontier(start_i, start_j, frontier)
        while frontier:
            index = self.rng.randrange(len(frontier))
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            cur_i, cur_j, d_i, d_j = frontier.pop()
            n_i, n_j = cur_i + d_i, cur_j + d_j
            if self.wall_status[n_i, n_j, 0]:
                continue
            self.wall_status[cur_i, cur_j, CHANNEL[(d_i, d_j)]] = 0
            self.wall_status[n_i, n_j, CHANNEL[OPPOSITE[(d_i, d_j)]]] = 0
            self.wall_status[n_i, n_j, 0] = 1
            self.memory.append((n_i, n_j))
            self._add_frontier(n_i, n_j, frontier)

        return self._to_maze(rows, cols)

    def _add_frontier(self, cell_i, cell_j, frontier):
        """Append walls leading from a visited cell to unvisited neighbours."""
        cell_rows, cell_cols = self.wall_status.shape[:2]
        for d_i, d_j in DIRECTIONS:
            n_i, n_j = cell_i + d_i, cell_j + d_j
            if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and not self.wall_status[n_i, n_j, 0]:
                frontier.append((cell_i, cell_j, d_i, d_j))

    def _to_maze(self, rows, cols):
        """Convert the wall status grid into a maze matrix (0 path, 1 wall)."""
        maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        cell_rows, cell_cols = self.wall_status.shape[:2]
        for i in range(cell_rows):
            for j in range(cell_cols):
                row, col = 2 * i + 1, 2 * j + 1
                maze[row, col] = PATH_VALUE
                if self.wall_status[i, j, CHANNEL[(-1, 0)]] == 0:
                    maze[row - 1, col] = PATH_VALUE
                if self.wall_status[i, j, CHANNEL[(1, 0)]] == 0:
                    maze[row + 1, col] = PATH_VALUE
                if self.wall_status[i, j, CHANNEL[(0, -1)]] == 0:
                    maze[row, col - 1] = PATH_VALUE
                if self.wall_status[i, j, CHANNEL[(0, 1)]] == 0:
                    maze[row, col + 1] = PATH_VALUE
        return maze
