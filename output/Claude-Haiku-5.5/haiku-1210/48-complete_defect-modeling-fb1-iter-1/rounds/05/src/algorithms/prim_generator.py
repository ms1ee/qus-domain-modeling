"""Prim's algorithm maze generation using a list of frontier walls."""

import numpy as np

CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


class PrimGenerator:
    """Carves a perfect maze with randomized Prim's algorithm.

    Attributes:
        memory: list of frontier walls as (wall_cell, target_cell) pairs.
        wall_status: array with 1 for closed walls and 0 for opened walls.
    """

    def __init__(self):
        self.memory = []
        self.wall_status = None

    def generate(self, shape, start, rng):
        """Generate a maze matrix of the given shape.

        Args:
            shape: (rows, cols) tuple.
            start: (row, col) cell start; must have even coordinates.
            rng: random.Random instance used for frontier selection.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 (open) and 1 (wall).
        """
        rows, cols = shape
        maze_map = np.ones((rows, cols), dtype=np.uint8)
        visited = np.zeros((rows, cols), dtype=bool)
        self.wall_status = np.ones((rows, cols), dtype=np.uint8)
        self.memory = []

        def open_cell(cell):
            visited[cell] = True
            maze_map[cell] = 0
            row, col = cell
            for d_row, d_col in CELL_STEPS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and not visited[n_row, n_col]:
                    wall = (row + d_row // 2, col + d_col // 2)
                    self.memory.append((wall, (n_row, n_col)))

        open_cell((start[0], start[1]))
        while self.memory:
            index = rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            wall, target = self.memory.pop()
            if visited[target]:
                continue
            maze_map[wall] = 0
            self.wall_status[wall] = 0
            open_cell(target)

        return maze_map
