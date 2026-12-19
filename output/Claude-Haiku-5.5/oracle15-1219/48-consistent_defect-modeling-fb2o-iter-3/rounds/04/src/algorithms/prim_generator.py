"""Prim-style maze generation using a wall-status cell vector."""

from __future__ import annotations

import random

import numpy as np

from algorithms.common import PATH_VALUE, WALL_VALUE, parse_point

_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))
# Index of the wall facing the opposite direction.
_OPPOSITE = (1, 0, 3, 2)


class PrimGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    The cell lattice is anchored at the requested start point (cells share the
    start's row and column parity), so the start is always a cell and is never
    moved. The cell vector has depth 5 per cell:
    [visited, north_wall, south_wall, west_wall, east_wall]; True means closed.

    Attributes:
        cell_vector: numpy bool array of shape (rows, cols, 5).
        memory: list of opened walls, each as ((r1, c1), (r2, c2)).
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.cell_vector = None
        self.memory = []

    @staticmethod
    def _in_bounds(row, col, rows, cols):
        return 0 <= row < rows and 0 <= col < cols

    def generate(self, size, start_point=None):
        """Generate a maze of shape size.

        Returns (maze_matrix int32 with 0 = path and 1 = wall, start_cell).
        start_cell equals the requested start.
        """
        rows, cols = int(size[0]), int(size[1])
        if rows < 3 or cols < 3:
            raise ValueError(f"PRIM generation requires at least 3x3, got ({rows}, {cols})")
        if start_point is None:
            start_point = [1, 1]
        s_row, s_col = parse_point(start_point, (rows, cols), "start_point")

        row_cells = list(range(s_row % 2, rows, 2))
        col_cells = list(range(s_col % 2, cols, 2))

        self.cell_vector = np.zeros((rows, cols, 5), dtype=bool)
        self.cell_vector[:, :, 1:] = True  # all walls closed initially
        self.cell_vector[s_row, s_col, 0] = True
        self.memory = []

        frontier = []
        for d in range(4):
            n_row = s_row + 2 * _STEPS[d][0]
            n_col = s_col + 2 * _STEPS[d][1]
            if self._in_bounds(n_row, n_col, rows, cols):
                frontier.append((s_row, s_col, d))

        while frontier:
            idx = self.rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            row, col, d = frontier.pop()
            n_row = row + 2 * _STEPS[d][0]
            n_col = col + 2 * _STEPS[d][1]
            if not self._in_bounds(n_row, n_col, rows, cols) or self.cell_vector[n_row, n_col, 0]:
                continue
            self.cell_vector[row, col, 1 + d] = False
            self.cell_vector[n_row, n_col, 1 + _OPPOSITE[d]] = False
            self.cell_vector[n_row, n_col, 0] = True
            self.memory.append(((row, col), (n_row, n_col)))
            for nd in range(4):
                a_row = n_row + 2 * _STEPS[nd][0]
                a_col = n_col + 2 * _STEPS[nd][1]
                if self._in_bounds(a_row, a_col, rows, cols) and not self.cell_vector[a_row, a_col, 0]:
                    frontier.append((n_row, n_col, nd))

        maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
        for r in row_cells:
            for c in col_cells:
                maze[r, c] = PATH_VALUE
        for (a_row, a_col), (b_row, b_col) in self.memory:
            maze[(a_row + b_row) // 2, (a_col + b_col) // 2] = PATH_VALUE

        return maze, (s_row, s_col)
