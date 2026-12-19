"""Prim's algorithm maze generator.

A ``vector`` holds, for every position of the maze in row-major order, a
pair ``[visit_flag, wall_status]``. The ``memory`` list records the walls
that were opened. The frontier of candidate (wall, cell) pairs is consumed
in random order, which keeps the maze fully connected.
"""
import random

import numpy as np

from algorithms.common import normalize_generation_start, validate_size
from config import PASSAGE, WALL

CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


class PrimGenerator:
    """Generate mazes using randomized Prim's algorithm."""

    algorithm_name = "prim"

    def __init__(self):
        self.vector = []
        self.memory = []
        self.maze_map = None
        self.start_point = None

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols) positive dimensions.
            start_point: [row, col] starting point (default [0, 0]).
            seed: Optional random seed for reproducibility.

        Returns:
            numpy.ndarray: uint8 maze matrix with values 0 (passage) and 1 (wall).

        Raises:
            MazeInputError: If size or start point is invalid.
        """
        rows, cols = validate_size(size)
        start = normalize_generation_start(start_point, (rows, cols))
        rng = random.Random(seed)

        maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        self.vector = [[0, WALL] for _ in range(rows * cols)]
        self.memory = []
        self.start_point = start
        frontier = []  # entries: (wall_position, target_cell)

        def index(row, col):
            return row * cols + col

        def visit(cell):
            row, col = cell
            self.vector[index(row, col)][0] = 1
            self.vector[index(row, col)][1] = PASSAGE
            maze_map[row, col] = PASSAGE
            for d_row, d_col in CELL_STEPS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and not self.vector[index(n_row, n_col)][0]:
                    wall = (row + d_row // 2, col + d_col // 2)
                    frontier.append((wall, (n_row, n_col)))

        visit(start)
        while frontier:
            pick = rng.randrange(len(frontier))
            frontier[pick], frontier[-1] = frontier[-1], frontier[pick]
            wall, target = frontier.pop()
            if self.vector[index(target[0], target[1])][0]:
                continue
            # Open the wall and move into the new cell.
            maze_map[wall] = PASSAGE
            self.vector[index(wall[0], wall[1])][1] = PASSAGE
            self.memory.append(wall)
            visit(target)

        self.maze_map = maze_map
        return maze_map.copy()
