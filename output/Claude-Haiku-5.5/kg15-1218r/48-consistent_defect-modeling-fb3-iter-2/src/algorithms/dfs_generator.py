"""Depth-first (recursive backtracker) maze generator.

The maze is built on a node lattice whose nodes sit at even row/column
indices. Carving a passage between two nodes opens the wall cell between
them, so the result is a perfect maze: acyclic and fully connected from the
starting node.
"""

import random

import numpy as np

from algorithms.grid_utils import DIRECTIONS, check_in_bounds, parse_point, parse_size, snap_to_node


class DFSGenerator:
    """Generate mazes with an iterative randomized depth-first search.

    Attributes:
        maze_map (numpy.ndarray): uint8 maze, 0 = path, 1 = wall.
        maze_state (numpy.ndarray): uint8 visit flags, 1 = visited.
        memory (list): stack of DFS states (node coordinates).
        start (tuple): snapped starting node.
    """

    def __init__(self, size, start_point=(0, 0), rng=None):
        rows, cols = parse_size(size)
        start = parse_point(start_point, "start_point")
        check_in_bounds(start, (rows, cols), "start_point")
        self.shape = (rows, cols)
        self.start = snap_to_node(start, self.shape, 0)
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        self.memory = []

    def generate(self):
        """Carve the maze and return it as a uint8 matrix (0 path, 1 wall)."""
        rows, cols = self.shape
        r0, c0 = self.start
        self.maze_map[:] = 1
        self.maze_state[:] = 0
        self.maze_map[r0, c0] = 0
        self.maze_state[r0, c0] = 1
        self.memory = [(r0, c0)]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and self.maze_state[n_row, n_col] == 0
                ):
                    options.append((n_row, n_col, row + d_row, col + d_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col, w_row, w_col = self.rng.choice(options)
            self.maze_map[w_row, w_col] = 0
            self.maze_map[n_row, n_col] = 0
            self.maze_state[n_row, n_col] = 1
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
