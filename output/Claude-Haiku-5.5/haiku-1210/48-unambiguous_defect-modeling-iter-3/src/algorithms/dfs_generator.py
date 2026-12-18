"""Depth-first (recursive backtracker) maze generation."""

import time

import numpy as np

from algorithms.common import (MOVES, cell_to_matrix, parse_cell_start,
                               validate_size)


class DFSGenerator:
    """Generate perfect mazes with an iterative depth-first search.

    Attributes:
        maze_map: uint8 matrix of shape (2n+1, 2n+1); 0 = path, 1 = wall.
        maze_state: uint8 matrix of shape (n, n); 1 = cell visited.
        memory: list recording the DFS visiting order of cells.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else np.random.default_rng()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=(0, 0)):
        """Generate a maze.

        Args:
            size: number of cells per side (maze matrix is (2*size+1) square).
            start_point: starting cell [row, col] in cell coordinates.

        Returns:
            dict with maze_matrix, start_point (matrix coords), end_point
            (matrix coords), generation_time.
        """
        n = validate_size(size)
        start_cell = parse_cell_start(start_point, n)
        t0 = time.perf_counter()

        rows = 2 * n + 1
        self.maze_map = np.ones((rows, rows), dtype=np.uint8)
        self.maze_state = np.zeros((n, n), dtype=np.uint8)
        self.memory = []

        stack = [start_cell]
        self.maze_state[start_cell] = 1
        self.maze_map[cell_to_matrix(start_cell)] = 0
        self.memory.append(start_cell)

        while stack:
            r, c = stack[-1]
            options = []
            for d_row, d_col in MOVES:
                n_row, n_col = r + d_row, c + d_col
                if 0 <= n_row < n and 0 <= n_col < n and self.maze_state[n_row, n_col] == 0:
                    options.append((n_row, n_col))
            if not options:
                stack.pop()
                continue
            n_row, n_col = options[int(self.rng.integers(len(options)))]
            # Carve the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * r + 1 + (n_row - r), 2 * c + 1 + (n_col - c)] = 0
            self.maze_map[cell_to_matrix((n_row, n_col))] = 0
            self.maze_state[n_row, n_col] = 1
            stack.append((n_row, n_col))
            self.memory.append((n_row, n_col))

        elapsed = time.perf_counter() - t0
        start_matrix = cell_to_matrix(start_cell)
        end_matrix = cell_to_matrix((n - 1, n - 1))
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": [int(start_matrix[0]), int(start_matrix[1])],
            "end_point": [int(end_matrix[0]), int(end_matrix[1])],
            "generation_time": float(elapsed),
        }
