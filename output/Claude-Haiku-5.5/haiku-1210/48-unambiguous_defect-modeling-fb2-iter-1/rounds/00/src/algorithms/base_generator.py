"""Base class shared by the maze generation algorithms.

Layout: a maze of shape (rows, cols) is built on a grid of cells located at
even matrix indices (2*i, 2*j). Odd indices hold passages (open) or walls.
"""

import time

import numpy as np

from .common import parse_point, parse_size


def cell_grid_shape(rows, cols):
    """Return the number of cells (cell_rows, cell_cols) for a matrix shape."""
    return (rows + 1) // 2, (cols + 1) // 2


def default_end_point(cell_rows, cell_cols, start):
    """Return the default end point: the bottom-right cell, or top-left if equal to start."""
    end = [2 * (cell_rows - 1), 2 * (cell_cols - 1)]
    if end == list(start):
        end = [0, 0]
    return end


class BaseGenerator:
    """Template for maze generators. Subclasses implement generate_maze."""

    algorithm_name = "base"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else np.random.default_rng()
        self.memory = []

    def generate_maze(self, rows, cols, start_cell):
        """Build and return a uint8 maze matrix. Implemented by subclasses."""
        raise NotImplementedError

    def generate(self, size, start_point=(0, 0)):
        """Generate a maze.

        start_point is given in matrix coordinates [row, column]. Points on
        wall positions are snapped to the enclosing cell, and the snapped
        coordinates are returned as start_point.

        Returns a dict with maze_matrix, generation_time, start_point, end_point.
        Raises ValueError for invalid input.
        """
        rows, cols = parse_size(size)
        sr, sc = parse_point(start_point, rows, cols, "start_point")
        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        start_cell = (sr // 2, sc // 2)

        self.memory = []
        began = time.perf_counter()
        maze = self.generate_maze(rows, cols, start_cell)
        elapsed = time.perf_counter() - began

        start = [2 * start_cell[0], 2 * start_cell[1]]
        end = default_end_point(cell_rows, cell_cols, start)
        return {
            "maze_matrix": np.asarray(maze, dtype=np.uint8),
            "generation_time": float(elapsed),
            "start_point": start,
            "end_point": end,
        }
