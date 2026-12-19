"""Prim-style maze generation based on a wall vector representation."""

import random
import time

import numpy as np

from algorithms.common import DIRECTIONS, cell_to_matrix, validate_cell_start, validate_size
from config import DEFAULT_CONFIG


class PrimGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    ``wall_vector`` has shape (size, size, 3). Index 0 is the visit flag,
    index 1 is the east wall status and index 2 is the south wall status
    (1 = standing wall, 0 = opened). The north and west walls of a cell are
    derived from its neighbours, so all four wall statuses are available.
    """

    name = "prim"

    def __init__(self):
        self.wall_vector = None
        self.memory = []

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            size: number of cells per side (positive integer).
            start_point: starting cell [row, col]; defaults to config value.
            seed: optional random seed for reproducibility.

        Returns:
            dict with maze_matrix (int32), generation_time, start_point and
            end_point (both in matrix coordinates).
        """
        began = time.perf_counter()
        cells = validate_size(size)
        if start_point is None:
            start_point = DEFAULT_CONFIG.default_start_prim
        start = validate_cell_start(start_point, cells)
        rng = random.Random(seed)

        self.wall_vector = np.zeros((cells, cells, 3), dtype=np.uint8)
        self.wall_vector[:, :, 1:] = 1
        self.wall_vector[start[0], start[1], 0] = 1
        self.memory = []
        self._add_frontier(start, cells)

        while self.memory:
            index = rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            origin, target = self.memory.pop()
            if self.wall_vector[target[0], target[1], 0]:
                continue
            self._open_wall(origin, target)
            self.wall_vector[target[0], target[1], 0] = 1
            self._add_frontier(target, cells)

        maze = self._to_maze_matrix(cells)
        elapsed = time.perf_counter() - began
        dim = 2 * cells + 1
        return {
            "maze_matrix": maze,
            "generation_time": float(elapsed),
            "start_point": list(cell_to_matrix(start)),
            "end_point": [dim - 2, dim - 2],
        }

    def get_walls(self, row, col, cells):
        """Return the statuses (north, south, west, east) of a cell's walls."""
        north = 1 if row == 0 else int(self.wall_vector[row - 1, col, 2])
        south = 1 if row == cells - 1 else int(self.wall_vector[row, col, 2])
        west = 1 if col == 0 else int(self.wall_vector[row, col - 1, 1])
        east = 1 if col == cells - 1 else int(self.wall_vector[row, col, 1])
        return north, south, west, east

    def _add_frontier(self, cell, cells):
        """Add edges from cell to all unvisited neighbours into memory."""
        row, col = cell
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < cells and 0 <= n_col < cells and not self.wall_vector[n_row, n_col, 0]:
                self.memory.append((cell, (n_row, n_col)))

    def _open_wall(self, origin, target):
        """Open the wall separating two adjacent cells."""
        if origin[0] == target[0]:
            col = min(origin[1], target[1])
            self.wall_vector[origin[0], col, 1] = 0
        else:
            row = min(origin[0], target[0])
            self.wall_vector[row, origin[1], 2] = 0

    def _to_maze_matrix(self, cells):
        """Convert the wall vector into a standard 0/1 maze matrix."""
        dim = 2 * cells + 1
        maze = np.ones((dim, dim), dtype=np.int32)
        for row in range(cells):
            for col in range(cells):
                north, south, west, east = self.get_walls(row, col, cells)
                maze[2 * row + 1, 2 * col + 1] = 0
                maze[2 * row, 2 * col + 1] = north
                maze[2 * row + 2, 2 * col + 1] = south
                maze[2 * row + 1, 2 * col] = west
                maze[2 * row + 1, 2 * col + 2] = east
        return maze
