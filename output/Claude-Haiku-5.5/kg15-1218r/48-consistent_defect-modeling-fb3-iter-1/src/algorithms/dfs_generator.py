"""Depth-first-search (recursive backtracker) maze generation."""

import random

import numpy as np

from .common import (
    DIRECTIONS,
    cell_grid_shape,
    end_position,
    parse_size,
    resolve_start,
)

DEFAULT_START = (0, 0)


class DFSGenerator:
    """Generates a perfect (acyclic, connected) maze using DFS carving.

    Attributes:
        maze_map: uint8 matrix of the maze (0 = path, 1 = wall).
        maze_state: uint8 visit-status matrix on the logical cell grid.
        memory: stack of DFS states (cell indices).
    """

    algorithm_name = "dfs"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns:
            (maze_matrix uint8, start_point [r, c], end_point [r, c])

        Raises:
            ValueError: for invalid size or start point.
        """
        rows, cols = parse_size(size)
        start = resolve_start(start_point, (rows, cols), DEFAULT_START)
        cell_rows, cell_cols = cell_grid_shape(rows, cols)

        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

        start_cell = (start[0] // 2, start[1] // 2)
        self.maze_state[start_cell] = 1
        self.maze_map[start] = 0
        self.memory = [start_cell]

        while self.memory:
            cur_i, cur_j = self.memory[-1]
            options = []
            for d_i, d_j in DIRECTIONS:
                n_i, n_j = cur_i + d_i, cur_j + d_j
                if (0 <= n_i < cell_rows and 0 <= n_j < cell_cols
                        and self.maze_state[n_i, n_j] == 0):
                    options.append((n_i, n_j))
            if not options:
                self.memory.pop()
                continue
            n_i, n_j = self.rng.choice(options)
            # Carve the passage between the two cells, then the target cell.
            self.maze_map[cur_i + n_i, cur_j + n_j] = 0
            self.maze_map[2 * n_i, 2 * n_j] = 0
            self.maze_state[n_i, n_j] = 1
            self.memory.append((n_i, n_j))

        end = end_position(rows, cols)
        return (
            self.maze_map.copy(),
            [int(start[0]), int(start[1])],
            [int(end[0]), int(end[1])],
        )
