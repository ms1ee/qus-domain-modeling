"""Prim's algorithm maze generation based on a wall-status grid."""

import random

import numpy as np

from .common import (
    DIRECTIONS,
    cell_grid_shape,
    end_position,
    parse_size,
    resolve_start,
)

DEFAULT_START = (1, 1)

# Depth-3 cell vector layout
VISITED = 0      # visit flag
NORTH_WALL = 1   # 1 = wall present between this cell and the cell above
WEST_WALL = 2    # 1 = wall present between this cell and the cell to the left
# The south and east walls are the north/west walls of neighbouring cells,
# so all four wall statuses of every cell are represented by the grid.


class PrimGenerator:
    """Generates a perfect maze with Prim's randomized algorithm.

    Attributes:
        wall_grid: uint8 array of shape (cell_rows, cell_cols, 3).
        memory: list of frontier edges ((from_cell), (to_cell)) still to be opened.
    """

    algorithm_name = "prim"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.wall_grid = None
        self.memory = []

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns:
            (maze_matrix int32, start_point [r, c], end_point [r, c])

        Raises:
            ValueError: for invalid size or start point.
        """
        rows, cols = parse_size(size)
        start = resolve_start(start_point, (rows, cols), DEFAULT_START)
        cell_rows, cell_cols = cell_grid_shape(rows, cols)

        self.wall_grid = np.ones((cell_rows, cell_cols, 3), dtype=np.uint8)
        self.wall_grid[:, :, VISITED] = 0

        start_cell = (start[0] // 2, start[1] // 2)
        self.wall_grid[start_cell[0], start_cell[1], VISITED] = 1
        self.memory = []
        self._add_frontier(start_cell, cell_rows, cell_cols)

        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            from_cell, to_cell = self.memory.pop()
            if self.wall_grid[to_cell[0], to_cell[1], VISITED]:
                continue
            self._open_wall(from_cell, to_cell)
            self.wall_grid[to_cell[0], to_cell[1], VISITED] = 1
            self._add_frontier(to_cell, cell_rows, cell_cols)

        matrix = self._to_maze_matrix(rows, cols, cell_rows, cell_cols)
        end = end_position(rows, cols)
        return (
            matrix.astype(np.int32),
            [int(start[0]), int(start[1])],
            [int(end[0]), int(end[1])],
        )

    def _add_frontier(self, cell, cell_rows, cell_cols):
        """Add edges from cell to unvisited neighbours to the memory list."""
        row, col = cell
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if (0 <= n_row < cell_rows and 0 <= n_col < cell_cols
                    and not self.wall_grid[n_row, n_col, VISITED]):
                self.memory.append((cell, (n_row, n_col)))

    def _open_wall(self, cell_a, cell_b):
        """Remove the wall shared by two adjacent cells."""
        if cell_a[0] != cell_b[0]:
            lower = cell_a if cell_a[0] > cell_b[0] else cell_b
            self.wall_grid[lower[0], lower[1], NORTH_WALL] = 0
        else:
            right = cell_a if cell_a[1] > cell_b[1] else cell_b
            self.wall_grid[right[0], right[1], WEST_WALL] = 0

    def _to_maze_matrix(self, rows, cols, cell_rows, cell_cols):
        """Convert the wall-status grid into a standard 0/1 maze matrix."""
        matrix = np.ones((rows, cols), dtype=np.uint8)
        for i in range(cell_rows):
            for j in range(cell_cols):
                matrix[2 * i, 2 * j] = 0
                if i > 0 and self.wall_grid[i, j, NORTH_WALL] == 0:
                    matrix[2 * i - 1, 2 * j] = 0
                if j > 0 and self.wall_grid[i, j, WEST_WALL] == 0:
                    matrix[2 * i, 2 * j - 1] = 0
        return matrix
