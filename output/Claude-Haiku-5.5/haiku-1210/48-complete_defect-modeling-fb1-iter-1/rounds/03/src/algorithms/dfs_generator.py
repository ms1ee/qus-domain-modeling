"""Depth-first search (recursive backtracker) maze generation."""

import numpy as np

CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


class DFSGenerator:
    """Carves a perfect maze using an explicit DFS stack.

    Attributes:
        memory: stack of visited cells used for backtracking.
        maze_state: visit-status matrix (1 = visited cell, 0 = unvisited).
    """

    def __init__(self):
        self.memory = []
        self.maze_state = None

    def generate(self, shape, start, rng):
        """Generate a maze matrix of the given shape.

        Args:
            shape: (rows, cols) tuple.
            start: (row, col) cell start; must have even coordinates.
            rng: random.Random instance used for neighbour selection.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 (open) and 1 (wall).
        """
        rows, cols = shape
        maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)

        s_row, s_col = start
        maze_map[s_row, s_col] = 0
        self.maze_state[s_row, s_col] = 1
        self.memory = [(s_row, s_col)]

        while self.memory:
            row, col = self.memory[-1]
            candidates = []
            for d_row, d_col in CELL_STEPS:
                n_row, n_col = row + d_row, col + d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and self.maze_state[n_row, n_col] == 0
                ):
                    candidates.append((n_row, n_col))
            if not candidates:
                self.memory.pop()
                continue
            n_row, n_col = rng.choice(candidates)
            maze_map[(row + n_row) // 2, (col + n_col) // 2] = 0
            maze_map[n_row, n_col] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return maze_map
