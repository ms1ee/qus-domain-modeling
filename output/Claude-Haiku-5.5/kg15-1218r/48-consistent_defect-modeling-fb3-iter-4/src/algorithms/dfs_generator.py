"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import (DIRECTIONS, bfs_distances, farthest_cell,
                               normalize_point, normalize_size, to_list)


class DFSGenerator:
    """Carves a perfect maze using an explicit DFS memory stack.

    Cells on the lattice share the parity of the start point, so every
    lattice node is reachable from the start. Non-lattice cells are either
    carved passages between nodes or remain walls.
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols).
            start_point: [row, col] starting coordinate (default [0, 0]).

        Returns:
            dict with maze_matrix (uint8), start_point, end_point, generation_time.

        Raises:
            ValueError: for invalid size or start point.
        """
        rows, cols = normalize_size(size)
        if start_point is None:
            start_point = [0, 0]
        start = normalize_point(start_point, rows, cols, "start_point")

        began = time.perf_counter()
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)  # 0 unvisited, 1 visited
        self.maze_map[start] = 0
        self.maze_state[start] = 1
        self.memory = [start]

        while self.memory:
            row, col = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + 2 * d_row, col + 2 * d_col
                if (0 <= n_row < rows and 0 <= n_col < cols
                        and self.maze_state[n_row, n_col] == 0):
                    options.append((n_row, n_col))
            if options:
                n_row, n_col = self._rng.choice(options)
                self.maze_map[(row + n_row) // 2, (col + n_col) // 2] = 0
                self.maze_map[n_row, n_col] = 0
                self.maze_state[n_row, n_col] = 1
                self.memory.append((n_row, n_col))
            else:
                self.memory.pop()  # backtrack

        elapsed = time.perf_counter() - began
        dist = bfs_distances(self.maze_map, start)
        end = farthest_cell(dist)
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": to_list(start),
            "end_point": to_list(end),
            "generation_time": float(elapsed),
        }
