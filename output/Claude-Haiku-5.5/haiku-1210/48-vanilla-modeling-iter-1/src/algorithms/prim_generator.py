"""Prim's algorithm maze generation using a per-cell 5-channel state vector."""

import random

import numpy as np

# Direction order: N, E, S, W. Channel index for direction d is d + 1.
# Channel 0 holds the visit flag; channels 1-4 hold wall statuses (1 = wall).
DIRS = ((-1, 0), (0, 1), (1, 0), (0, -1))


class PrimGenerator:
    """Generates a perfect maze with randomized Prim's algorithm."""

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.wall_status = None
        self.visit_flags = None
        self.memory = []
        self.cell_shape = (0, 0)
        self._rows = 0
        self._cols = 0

    def generate(self, rows, cols, start_point):
        """Generate a (rows, cols) uint8 maze starting from an even-coordinate cell."""
        start_row, start_col = int(start_point[0]), int(start_point[1])
        if start_row % 2 or start_col % 2:
            raise ValueError("start point must be on a cell position (even row and column)")

        self._rows, self._cols = rows, cols
        cell_rows, cell_cols = (rows + 1) // 2, (cols + 1) // 2
        self.cell_shape = (cell_rows, cell_cols)

        self.wall_status = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
        self.wall_status[:, :, 1:] = 1
        self.visit_flags = self.wall_status[:, :, 0]

        start_cell = (start_row // 2, start_col // 2)
        self.visit_flags[start_cell] = 1
        self.memory = []
        self._add_walls(*start_cell)

        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            cell_row, cell_col, direction = self.memory.pop()
            d_row, d_col = DIRS[direction]
            n_row, n_col = cell_row + d_row, cell_col + d_col
            if self.visit_flags[n_row, n_col] == 0:
                self.wall_status[cell_row, cell_col, direction + 1] = 0
                self.wall_status[n_row, n_col, (direction + 2) % 4 + 1] = 0
                self.visit_flags[n_row, n_col] = 1
                self._add_walls(n_row, n_col)

        return self._to_maze()

    def _add_walls(self, cell_row, cell_col):
        """Record walls of a cell that lead to unvisited in-bounds neighbours."""
        cell_rows, cell_cols = self.cell_shape
        for direction, (d_row, d_col) in enumerate(DIRS):
            n_row, n_col = cell_row + d_row, cell_col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols and self.visit_flags[n_row, n_col] == 0:
                self.memory.append((cell_row, cell_col, direction))

    def _to_maze(self):
        """Convert the wall-status grid into a standard (rows, cols) maze matrix."""
        cell_rows, cell_cols = self.cell_shape
        maze = np.ones((self._rows, self._cols), dtype=np.uint8)
        for i in range(cell_rows):
            for j in range(cell_cols):
                maze[2 * i, 2 * j] = 0
                if j + 1 < cell_cols and self.wall_status[i, j, 2] == 0:
                    maze[2 * i, 2 * j + 1] = 0
                if i + 1 < cell_rows and self.wall_status[i, j, 3] == 0:
                    maze[2 * i + 1, 2 * j] = 0
        return maze
