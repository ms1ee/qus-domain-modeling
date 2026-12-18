"""Prim's algorithm maze generator."""

import random

import numpy as np

from algorithms.common import DIRECTIONS, normalize_point, validate_size


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm.

    Attributes:
        wall_status_vector: array of shape (cell_rows, cell_cols, 5) with
            [visited, wall_up, wall_down, wall_left, wall_right] per cell.
        memory: list of opened walls as (row, col, direction_index).
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.wall_status_vector = None
        self.memory = []

    def _visit(self, i, j, frontier):
        vec = self.wall_status_vector
        vec[i, j, 0] = 1
        n_rows, n_cols = vec.shape[0], vec.shape[1]
        for d, (di, dj) in enumerate(DIRECTIONS):
            ni, nj = i + di, j + dj
            if 0 <= ni < n_rows and 0 <= nj < n_cols and not vec[ni, nj, 0]:
                frontier.append((i, j, d))

    def generate(self, size, start_point=(0, 0)):
        """Generate a size x size maze starting from start_point.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 and 1.
        """
        size = validate_size(size)
        start = normalize_point(start_point, "start_point")
        if not (0 <= start[0] < size and 0 <= start[1] < size):
            raise ValueError(f"start_point {start} is out of bounds for size {size}")

        off_r, off_c = start[0] % 2, start[1] % 2
        n_rows = len(range(off_r, size, 2))
        n_cols = len(range(off_c, size, 2))

        vec = np.zeros((n_rows, n_cols, 5), dtype=np.uint8)
        vec[:, :, 1:] = 1  # all walls initially present
        self.wall_status_vector = vec
        self.memory = []

        frontier = []
        si, sj = start[0] // 2, start[1] // 2
        self._visit(si, sj, frontier)

        while frontier:
            idx = self.rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            i, j, d = frontier.pop()
            di, dj = DIRECTIONS[d]
            ni, nj = i + di, j + dj
            if vec[ni, nj, 0]:
                continue
            vec[i, j, d + 1] = 0               # open wall on this side
            vec[ni, nj, (d ^ 1) + 1] = 0       # open opposite wall
            self.memory.append((i, j, d))      # record opened wall
            self._visit(ni, nj, frontier)

        maze = np.ones((size, size), dtype=np.uint8)
        for i in range(n_rows):
            for j in range(n_cols):
                r, c = off_r + 2 * i, off_c + 2 * j
                maze[r, c] = 0
                if j + 1 < n_cols and vec[i, j, 4] == 0:
                    maze[r, c + 1] = 0
                if i + 1 < n_rows and vec[i, j, 2] == 0:
                    maze[r + 1, c] = 0
        return maze
