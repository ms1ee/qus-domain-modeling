"""Prim-style randomized maze generation driven by a wall vector."""

import random

import numpy as np

from .grid_utils import cell_count


class PrimGenerator:
    """Generate a perfect maze using randomized Prim's algorithm.

    ``wall_vector`` is a flat list with one entry per logical cell. Each entry
    is a depth-5 vector ``[visited, up, down, left, right]`` where ``visited``
    is 0/1 and each wall flag is 1 while the wall is present, 0 once opened.

    ``memory`` records every opened wall as ``((row, col), (row, col))`` pairs.
    """

    DIR_INDEX = {(-1, 0): 1, (1, 0): 2, (0, -1): 3, (0, 1): 4}
    OPPOSITE = {1: 2, 2: 1, 3: 4, 4: 3}
    DOWN = 2
    RIGHT = 4

    def __init__(self, size, rng=None):
        self.size = int(size)
        self.cells = cell_count(self.size)
        self.wall_vector = [[0, 1, 1, 1, 1] for _ in range(self.cells * self.cells)]
        self.memory = []
        self.rng = rng if rng is not None else random.Random()

    def _index(self, row, col):
        return row * self.cells + col

    def generate(self, start_point):
        """Generate the maze starting at ``start_point`` (matrix coordinates, even values).

        Returns the uint8 maze matrix.
        """
        start_row, start_col = start_point
        if start_row % 2 or start_col % 2:
            raise ValueError("start_point must lie on a cell position (even row and column)")
        start = (start_row // 2, start_col // 2)

        frontier = []
        self._visit(start, frontier)
        while frontier:
            pick = self.rng.randrange(len(frontier))
            frontier[pick], frontier[-1] = frontier[-1], frontier[pick]
            origin, target = frontier.pop()
            if self.wall_vector[self._index(*target)][0]:
                continue
            self._open_wall(origin, target)
            self.memory.append((origin, target))
            self._visit(target, frontier)
        return self.to_maze_matrix()

    def _visit(self, cell, frontier):
        row, col = cell
        self.wall_vector[self._index(row, col)][0] = 1
        for (d_row, d_col) in self.DIR_INDEX:
            n_row = row + d_row
            n_col = col + d_col
            if (0 <= n_row < self.cells and 0 <= n_col < self.cells
                    and not self.wall_vector[self._index(n_row, n_col)][0]):
                frontier.append((cell, (n_row, n_col)))

    def _open_wall(self, origin, target):
        d_row = target[0] - origin[0]
        d_col = target[1] - origin[1]
        direction = self.DIR_INDEX[(d_row, d_col)]
        self.wall_vector[self._index(*origin)][direction] = 0
        self.wall_vector[self._index(*target)][self.OPPOSITE[direction]] = 0

    def to_maze_matrix(self):
        """Convert the wall vector into a standard uint8 maze matrix."""
        maze = np.ones((self.size, self.size), dtype=np.uint8)
        n = self.cells
        for row in range(n):
            for col in range(n):
                vector = self.wall_vector[self._index(row, col)]
                maze[2 * row, 2 * col] = 0
                if row + 1 < n and vector[self.DOWN] == 0:
                    maze[2 * row + 1, 2 * col] = 0
                if col + 1 < n and vector[self.RIGHT] == 0:
                    maze[2 * row, 2 * col + 1] = 0
        return maze
