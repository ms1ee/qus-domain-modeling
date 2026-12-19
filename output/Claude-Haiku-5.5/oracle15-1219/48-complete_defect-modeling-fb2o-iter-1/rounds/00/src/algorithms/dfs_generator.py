"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from algorithms.generator_common import (
    carve_passage,
    cell_neighbors,
    cell_to_matrix,
    create_wall_grid,
)
from config import MAZE_PATH_VALUE


class DFSGenerator:
    """Generate perfect mazes with an explicit DFS stack.

    Attributes:
        memory: DFS stack of visited cells (records the search state).
        maze_map: the generated maze matrix (uint8, 0/1).
        maze_state: boolean visit-status matrix over the cell grid.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.memory = []
        self.maze_map = None
        self.maze_state = None

    def generate(self, cell_count, start_cell, rng):
        """Build a maze starting the carving from start_cell.

        Args:
            cell_count: number of cells per side.
            start_cell: (row, col) cell coordinates.
            rng: random.Random instance used for neighbour selection.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 and 1.
        """
        maze = create_wall_grid(cell_count)
        visited = np.zeros((cell_count, cell_count), dtype=bool)

        self.memory = [start_cell]
        visited[start_cell] = True
        m_start = cell_to_matrix(start_cell)
        maze[m_start[0], m_start[1]] = MAZE_PATH_VALUE

        while self.memory:
            current = self.memory[-1]
            unvisited = [
                nb for nb in cell_neighbors(current, cell_count) if not visited[nb]
            ]
            if not unvisited:
                self.memory.pop()
                continue
            chosen = rng.choice(unvisited)
            carve_passage(maze, current, chosen)
            visited[chosen] = True
            self.memory.append(chosen)

        self.maze_map = maze
        self.maze_state = visited
        return maze
