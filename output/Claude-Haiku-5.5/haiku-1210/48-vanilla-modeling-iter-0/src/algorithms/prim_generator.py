"""PRIM-based maze generator."""

import random

import numpy as np

from algorithms.common import snap_start_point, validate_size

WALL_UP = 1
WALL_DOWN = 2
WALL_LEFT = 3
WALL_RIGHT = 4

WALL_DIRECTIONS = {
    WALL_UP: (-1, 0),
    WALL_DOWN: (1, 0),
    WALL_LEFT: (0, -1),
    WALL_RIGHT: (0, 1),
}

OPPOSITE_WALL = {
    WALL_UP: WALL_DOWN,
    WALL_DOWN: WALL_UP,
    WALL_LEFT: WALL_RIGHT,
    WALL_RIGHT: WALL_LEFT,
}


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm.

    Each cell is described by a depth-5 vector:
    [visited_flag, wall_up, wall_down, wall_left, wall_right],
    where a wall value of 1 means the wall is present and 0 means it is open.
    The vector grid is converted into a standard maze matrix at the end.
    """

    algorithm_name = "prim"

    def __init__(self):
        self.size = 0
        self.cell_vector = None
        self.memory = []

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze of shape (size, size) and return it as uint8 (0 path, 1 wall)."""
        size = validate_size(size)
        start_row, start_col = snap_start_point(start_point, size)
        rng = rng if rng is not None else random.Random()

        self.size = size
        cells = (size + 1) // 2
        self.cell_vector = np.zeros((cells, cells, 5), dtype=np.uint8)
        self.cell_vector[:, :, 1:] = 1  # all walls present initially

        s_row, s_col = start_row // 2, start_col // 2
        self.cell_vector[s_row, s_col, 0] = 1
        self.memory = []
        self._add_frontier_walls(s_row, s_col, cells)

        while self.memory:
            # Randomly select a recorded wall and remove it from memory.
            index = rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            c_row, c_col, wall = self.memory.pop()
            d_row, d_col = WALL_DIRECTIONS[wall]
            n_row, n_col = c_row + d_row, c_col + d_col
            if not (0 <= n_row < cells and 0 <= n_col < cells):
                continue
            if self.cell_vector[n_row, n_col, 0]:
                continue  # neighbour already in the maze
            self.cell_vector[c_row, c_col, wall] = 0
            self.cell_vector[n_row, n_col, OPPOSITE_WALL[wall]] = 0
            self.cell_vector[n_row, n_col, 0] = 1
            self._add_frontier_walls(n_row, n_col, cells)

        return self._to_maze_matrix()

    def _add_frontier_walls(self, c_row, c_col, cells):
        """Record walls of a cell that lead to unvisited neighbours."""
        for wall, (d_row, d_col) in WALL_DIRECTIONS.items():
            n_row, n_col = c_row + d_row, c_col + d_col
            if 0 <= n_row < cells and 0 <= n_col < cells and not self.cell_vector[n_row, n_col, 0]:
                self.memory.append((c_row, c_col, wall))

    def _to_maze_matrix(self):
        """Convert the wall-status vector grid into a standard maze matrix."""
        size = self.size
        cells = self.cell_vector.shape[0]
        maze = np.ones((size, size), dtype=np.uint8)
        for i in range(cells):
            for j in range(cells):
                maze[2 * i, 2 * j] = 0
                if self.cell_vector[i, j, WALL_RIGHT] == 0:
                    maze[2 * i, 2 * j + 1] = 0
                if self.cell_vector[i, j, WALL_DOWN] == 0:
                    maze[2 * i + 1, 2 * j] = 0
        return maze
