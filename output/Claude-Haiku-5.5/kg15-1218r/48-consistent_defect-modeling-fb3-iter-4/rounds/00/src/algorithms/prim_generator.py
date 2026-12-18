"""Prim's algorithm maze generation."""

import random
import time

import numpy as np

from algorithms.common import (DIRECTIONS, bfs_distances, farthest_cell,
                               normalize_point, normalize_size, to_list)


class PrimGenerator:
    """Generates a perfect maze with Prim's randomized algorithm.

    ``wall_state_vector`` has shape (rows, cols, 5). Index 0 is the visit flag
    of a node; indices 1..4 are the wall statuses (1 = closed) for the up,
    down, left and right sides in the order of ``DIRECTIONS``.
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.wall_state_vector = None
        self.memory = []

    def _push_frontier(self, node, rows, cols):
        row, col = node
        for direction, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols:
                self.memory.append((row, col, direction))

    def generate(self, size, start_point=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols).
            start_point: [row, col] starting coordinate (default [1, 1]).

        Returns:
            dict with maze_matrix (int32), start_point, end_point, generation_time.

        Raises:
            ValueError: for invalid size or start point.
        """
        rows, cols = normalize_size(size)
        if start_point is None:
            start_point = [1, 1]
        start = normalize_point(start_point, rows, cols, "start_point")

        began = time.perf_counter()
        vec = np.zeros((rows, cols, 5), dtype=np.uint8)
        vec[:, :, 1:] = 1  # all walls closed
        self.wall_state_vector = vec
        vec[start[0], start[1], 0] = 1
        self.memory = []
        self._push_frontier(start, rows, cols)

        while self.memory:
            index = self._rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            row, col, direction = self.memory.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if vec[n_row, n_col, 0]:
                continue  # neighbour already in the maze
            vec[row, col, 1 + direction] = 0
            vec[n_row, n_col, 1 + (direction ^ 1)] = 0
            vec[n_row, n_col, 0] = 1
            self._push_frontier((n_row, n_col), rows, cols)

        # Convert the wall-state matrix into a standard 0/1 maze.
        maze = np.ones((rows, cols), dtype=np.int32)
        for row, col in np.argwhere(vec[:, :, 0] == 1):
            row, col = int(row), int(col)
            maze[row, col] = 0
            for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                b_row, b_col = row + d_row, col + d_col
                if 0 <= b_row < rows and 0 <= b_col < cols:
                    maze[b_row, b_col] = vec[row, col, 1 + direction]

        elapsed = time.perf_counter() - began
        dist = bfs_distances(maze, start)
        end = farthest_cell(dist)
        return {
            "maze_matrix": maze,
            "start_point": to_list(start),
            "end_point": to_list(end),
            "generation_time": float(elapsed),
        }
