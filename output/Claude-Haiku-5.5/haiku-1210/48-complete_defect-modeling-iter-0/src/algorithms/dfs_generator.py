"""Depth-first search (recursive backtracker) maze generator."""
import random

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect mazes with an explicit DFS stack.

    Attributes:
        maze_map: uint8 matrix of shape (2*rows+1, 2*cols+1); 1 = wall, 0 = open.
        maze_state: uint8 matrix of shape (rows, cols); 1 = visited cell.
        memory: list used as DFS stack of visited cell coordinates (cell space).
    """

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, rows, cols, start=(0, 0)):
        """Generate a maze with ``rows`` x ``cols`` cells starting from cell ``start``.

        Returns:
            numpy.ndarray (uint8) of shape (2*rows+1, 2*cols+1) with values 0/1.
        """
        self.maze_map = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        sr, sc = int(start[0]), int(start[1])

        self.maze_state[sr, sc] = 1
        self.maze_map[2 * sr + 1, 2 * sc + 1] = 0
        self.memory = [(sr, sc)]

        while self.memory:
            r, c = self.memory[-1]
            candidates = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and self.maze_state[nr, nc] == 0:
                    candidates.append((nr, nc, dr, dc))
            if not candidates:
                self.memory.pop()
                continue
            nr, nc, dr, dc = self.rng.choice(candidates)
            # carve the wall between current cell and chosen neighbour
            self.maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
            self.maze_map[2 * nr + 1, 2 * nc + 1] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))

        return self.maze_map
