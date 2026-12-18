"""Prim's algorithm based maze generation using a wall-status vector."""
import random
import time

import numpy as np

from algorithms.grid_utils import cell_grid_shape, snap_to_cell, validate_size

# Wall index order: 0 = north, 1 = south, 2 = east, 3 = west.
PRIM_DIRECTIONS = ((-1, 0), (1, 0), (0, 1), (0, -1))
OPPOSITE_WALL = (1, 0, 3, 2)


class PrimGenerator:
    """Generates perfect mazes with Prim's randomized spanning tree algorithm.

    Attributes:
        memory: list of opened walls (row, col, wall_index) in opening order.
        wall_vector: 2-D grid of cells. Each cell is a list of depth 3:
            [visited_flag, [north, south, east, west] wall flags, cell_index].
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.wall_vector = []

    def generate(self, size, start_point=(1, 1)):
        """Generate a maze of the given matrix size.

        Args:
            size: int or (rows, cols) matrix dimensions.
            start_point: [row, col] starting point; snapped to the nearest cell.

        Returns:
            dict with maze_matrix (int32), start_point, end_point and generation_time.
        """
        began = time.perf_counter()
        rows, cols = validate_size(size)
        n_rows, n_cols = cell_grid_shape(rows, cols)
        sr, sc = snap_to_cell(start_point, rows, cols, "start_point")

        self.memory = []
        self.wall_vector = [
            [[False, [True, True, True, True], r * n_cols + c] for c in range(n_cols)]
            for r in range(n_rows)
        ]
        self.wall_vector[sr][sc][0] = True
        frontier = self._cell_walls(sr, sc, n_rows, n_cols)

        while frontier:
            idx = self.rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            r, c, d = frontier.pop()
            dr, dc = PRIM_DIRECTIONS[d]
            nr, nc = r + dr, c + dc
            if self.wall_vector[nr][nc][0]:
                continue
            self.wall_vector[r][c][1][d] = False
            self.wall_vector[nr][nc][1][OPPOSITE_WALL[d]] = False
            self.memory.append((r, c, d))
            self.wall_vector[nr][nc][0] = True
            frontier.extend(self._cell_walls(nr, nc, n_rows, n_cols))

        maze = self._to_matrix(rows, cols, n_rows, n_cols)
        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze,
            "start_point": [2 * sr + 1, 2 * sc + 1],
            "end_point": [2 * (n_rows - 1) + 1, 2 * (n_cols - 1) + 1],
            "generation_time": float(elapsed),
        }

    @staticmethod
    def _cell_walls(r, c, n_rows, n_cols):
        """Return candidate walls (row, col, wall_index) leaving cell (r, c)."""
        return [
            (r, c, d)
            for d, (dr, dc) in enumerate(PRIM_DIRECTIONS)
            if 0 <= r + dr < n_rows and 0 <= c + dc < n_cols
        ]

    def _to_matrix(self, rows, cols, n_rows, n_cols):
        """Convert the wall-status vector into a 0/1 maze matrix (int32)."""
        maze = np.ones((rows, cols), dtype=np.int32)
        for r in range(n_rows):
            for c in range(n_cols):
                walls = self.wall_vector[r][c][1]
                maze[2 * r + 1, 2 * c + 1] = 0
                if not walls[2] and c + 1 < n_cols:
                    maze[2 * r + 1, 2 * c + 2] = 0
                if not walls[1] and r + 1 < n_rows:
                    maze[2 * r + 2, 2 * c + 1] = 0
        return maze
