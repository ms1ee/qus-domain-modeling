"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from algorithms.base import check_cell_in_range, validate_size
from config import DIRECTIONS, PATH_VALUE, WALL_VALUE


class DFSGenerator:
    """Generates perfect mazes with an iterative randomized depth-first search.

    Attributes:
        maze_map (numpy.ndarray): maze matrix of shape (2n+1, 2n+1), uint8, 0 = path, 1 = wall.
        maze_state (numpy.ndarray): cell visit status of shape (n, n), 0 = unvisited, 1 = visited.
        memory (list): DFS stack of cell coordinates (cell space).
    """

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None):
        """Generate a maze.

        Args:
            size: number of cells per side (positive int).
            start_point: [row, col] starting cell in cell space, default [0, 0].

        Returns:
            numpy.ndarray: uint8 maze matrix with values 0 and 1.
        """
        n = validate_size(size)
        if start_point is None:
            start_point = [0, 0]
        s_row, s_col = check_cell_in_range(start_point, n, "start_point")

        dim = 2 * n + 1
        self.maze_map = np.full((dim, dim), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((n, n), dtype=np.uint8)
        self.memory = []

        self.maze_state[s_row, s_col] = 1
        self.maze_map[2 * s_row + 1, 2 * s_col + 1] = PATH_VALUE
        self.memory.append((s_row, s_col))

        while self.memory:
            row, col = self.memory[-1]
            unvisited = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < n and 0 <= n_col < n and self.maze_state[n_row, n_col] == 0:
                    unvisited.append((n_row, n_col))
            if not unvisited:
                self.memory.pop()
                continue
            n_row, n_col = self._rng.choice(unvisited)
            self.maze_state[n_row, n_col] = 1
            # Open the wall between the two cells, then the neighbour cell itself.
            self.maze_map[row + n_row + 1, col + n_col + 1] = PATH_VALUE
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = PATH_VALUE
            self.memory.append((n_row, n_col))

        return self.maze_map.copy()
