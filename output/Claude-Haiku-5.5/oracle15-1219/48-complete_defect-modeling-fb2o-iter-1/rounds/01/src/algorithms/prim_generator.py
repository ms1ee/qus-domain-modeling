"""Prim's algorithm based maze generation."""

import numpy as np

from algorithms.generator_common import (
    carve_passage,
    cell_neighbors,
    cell_to_matrix,
    create_wall_grid,
)
from config import MAZE_PATH_VALUE


class PrimGenerator:
    """Generate perfect mazes by opening randomly chosen frontier walls.

    Attributes:
        memory: list of frontier walls as (inside_cell, outside_cell) pairs.
        visit_flags: boolean vector over cells marking maze membership.
    """

    algorithm_name = "prim"

    def __init__(self):
        self.memory = []
        self.visit_flags = None

    def _add_walls(self, cell, cell_count):
        """Push every wall of cell that leads to a cell not yet in the maze."""
        for neighbor in cell_neighbors(cell, cell_count):
            if not self.visit_flags[neighbor]:
                self.memory.append((cell, neighbor))

    def generate(self, cell_count, start_cell, rng):
        """Build a maze starting from start_cell.

        Args:
            cell_count: number of cells per side.
            start_cell: (row, col) cell coordinates.
            rng: random.Random instance used for frontier selection.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 and 1.
        """
        maze = create_wall_grid(cell_count)
        self.visit_flags = np.zeros((cell_count, cell_count), dtype=bool)
        self.memory = []

        self.visit_flags[start_cell] = True
        m_start = cell_to_matrix(start_cell)
        maze[m_start[0], m_start[1]] = MAZE_PATH_VALUE
        self._add_walls(start_cell, cell_count)

        while self.memory:
            index = rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            inside, outside = self.memory.pop()
            if self.visit_flags[outside]:
                continue
            carve_passage(maze, inside, outside)
            self.visit_flags[outside] = True
            self._add_walls(outside, cell_count)

        return maze
