"""Depth-first search (recursive backtracker) maze generator."""

import time

import numpy as np

from algorithms.common import farthest_open_cell, normalize_point

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze by randomized depth-first carving.

    Attributes:
        size: number of cells per side.
        start_point: starting cell in cell coordinates [row, col].
        maze_map: uint8 matrix of shape (2*size+1, 2*size+1); 1 = wall, 0 = path.
        maze_state: visit status matrix of shape (size, size); 1 = visited.
        memory: list of recorded DFS events ("visit"/"backtrack", (row, col)).
    """

    def __init__(self, size, start_point=None, rng=None):
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise ValueError("size must be an integer")
        if size <= 0:
            raise ValueError("size must be a positive integer")
        self.size = int(size)
        if start_point is None:
            start_point = [0, 0]
        start = normalize_point(start_point, "start_point")
        if not (0 <= start[0] < self.size and 0 <= start[1] < self.size):
            raise ValueError(
                f"start_point {start} is out of bounds for a maze of {self.size} cells per side"
            )
        self.start_point = start
        self.rng = rng if rng is not None else np.random.default_rng()
        n = self.size
        self.maze_map = np.ones((2 * n + 1, 2 * n + 1), dtype=np.uint8)
        self.maze_state = np.zeros((n, n), dtype=np.uint8)
        self.memory = []

    def generate(self):
        """Generate the maze.

        Returns a dict with maze_matrix, start_point, end_point and generation_time.
        """
        began = time.perf_counter()
        n = self.size
        s_row, s_col = self.start_point
        self.maze_map[2 * s_row + 1, 2 * s_col + 1] = 0
        self.maze_state[s_row, s_col] = 1
        stack = [(s_row, s_col)]
        self.memory.append(("visit", (s_row, s_col)))

        while stack:
            row, col = stack[-1]
            options = []
            for d_row, d_col in _DIRS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < n and 0 <= n_col < n and self.maze_state[n_row, n_col] == 0:
                    options.append((n_row, n_col))
            if options:
                n_row, n_col = options[int(self.rng.integers(len(options)))]
                # carve the wall between the two cells, then the new cell
                self.maze_map[row + n_row + 1, col + n_col + 1] = 0
                self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
                self.maze_state[n_row, n_col] = 1
                stack.append((n_row, n_col))
                self.memory.append(("visit", (n_row, n_col)))
            else:
                stack.pop()
                self.memory.append(("backtrack", (row, col)))

        entrance = [2 * s_row + 1, 2 * s_col + 1]
        exit_point = farthest_open_cell(self.maze_map, entrance)
        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": entrance,
            "end_point": exit_point,
            "generation_time": elapsed,
        }
