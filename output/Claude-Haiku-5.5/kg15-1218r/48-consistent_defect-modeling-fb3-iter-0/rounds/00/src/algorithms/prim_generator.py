"""Prim's algorithm based maze generation."""

import time
from dataclasses import dataclass

import numpy as np

from algorithms.common import DIRECTIONS, OPPOSITE_DIRECTION, WALL_ATTRIBUTES, parse_size, snap_to_cell


@dataclass
class Cell:
    """A maze cell with a visit flag and the status of its four walls.

    A wall value of True means the wall is closed.
    """

    row: int
    column: int
    visited: bool = False
    wall_top: bool = True
    wall_right: bool = True
    wall_bottom: bool = True
    wall_left: bool = True


class PrimGenerator:
    """Generates a perfect maze with randomized Prim's algorithm.

    The wall-status grid (cell_grid) is converted into the standard matrix
    of shape (2*rows+1, 2*cols+1) where 0 is a path and 1 is a wall.
    """

    algorithm_name = "prim"

    def __init__(self):
        self.memory = []
        self.cell_grid = []
        self.generation_time = 0.0

    def generate(self, size, start_point=(1, 1), seed=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols) number of cells.
            start_point: [row, col] matrix coordinate; snapped to the enclosing cell.
            seed: optional random seed.

        Returns:
            dict with maze_matrix (int32), start_point, end_point, generation_time.

        Raises:
            TypeError / ValueError on invalid input.
        """
        rows, cols = parse_size(size)
        height, width = 2 * rows + 1, 2 * cols + 1
        start_row, start_col = snap_to_cell(start_point, (height, width), (rows, cols), "start_point")
        rng = np.random.default_rng(seed)

        began = time.perf_counter()
        self.cell_grid = [[Cell(r, c) for c in range(cols)] for r in range(rows)]
        self.memory = []
        frontier = []

        def add_walls(row, col):
            for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols:
                    frontier.append((row, col, direction))

        self.cell_grid[start_row][start_col].visited = True
        add_walls(start_row, start_col)

        while frontier:
            index = int(rng.integers(len(frontier)))
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            row, col, direction = frontier.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_row, n_col = row + d_row, col + d_col
            cell = self.cell_grid[row][col]
            neighbour = self.cell_grid[n_row][n_col]
            if neighbour.visited:
                continue
            # Open the wall shared by both cells.
            setattr(cell, WALL_ATTRIBUTES[direction], False)
            setattr(neighbour, WALL_ATTRIBUTES[OPPOSITE_DIRECTION[direction]], False)
            neighbour.visited = True
            self.memory.append((row, col, n_row, n_col))
            add_walls(n_row, n_col)

        maze = self._to_matrix(rows, cols)
        self.generation_time = time.perf_counter() - began
        return {
            "maze_matrix": maze,
            "start_point": [2 * start_row + 1, 2 * start_col + 1],
            "end_point": [height - 2, width - 2],
            "generation_time": self.generation_time,
        }

    def _to_matrix(self, rows, cols):
        """Convert the wall-status grid into a standard 0/1 maze matrix."""
        maze = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.int32)
        for row in range(rows):
            for col in range(cols):
                cell = self.cell_grid[row][col]
                maze[2 * row + 1, 2 * col + 1] = 0
                if not cell.wall_right:
                    maze[2 * row + 1, 2 * col + 2] = 0
                if not cell.wall_bottom:
                    maze[2 * row + 2, 2 * col + 1] = 0
        return maze
