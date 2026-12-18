"""Prim-style randomized maze generation."""

import random

import numpy as np

from algorithms.base import OPEN, WALL, normalize_point, normalize_size, snap_to_cell


class PrimGenerator:
    """Generates a perfect maze with randomized Prim's algorithm.

    cell_info is a depth-5 vector per passage cell:
        index 0: visited flag
        index 1: wall above, 2: wall below, 3: wall left, 4: wall right
    memory holds frontier edges as (cell_row, cell_col, direction).
    """

    algorithm_name = "prim"
    VISITED = 0
    UP, DOWN, LEFT, RIGHT = 1, 2, 3, 4
    DIRECTIONS = {UP: (-1, 0), DOWN: (1, 0), LEFT: (0, -1), RIGHT: (0, 1)}
    OPPOSITE = {UP: DOWN, DOWN: UP, LEFT: RIGHT, RIGHT: LEFT}

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.cell_info = None
        self.wall_matrix = None
        self.visit_flags = None
        self.memory = []
        self.start_point = None
        self._cells = (0, 0)

    def generate(self, size, start_point=(0, 0)) -> np.ndarray:
        rows, cols = normalize_size(size)
        cell_rows, cell_cols = (rows - 1) // 2, (cols - 1) // 2
        self._cells = (cell_rows, cell_cols)

        self.cell_info = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
        self.cell_info[:, :, 1:] = 1  # every cell starts fully walled

        start = snap_to_cell((rows, cols), normalize_point(start_point, (rows, cols)))
        self.start_point = start
        start_cell = ((start[0] - 1) // 2, (start[1] - 1) // 2)
        self.cell_info[start_cell[0], start_cell[1], self.VISITED] = 1

        self.memory = []
        self._add_frontier(start_cell)
        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            ci, cj, direction = self.memory.pop()
            di, dj = self.DIRECTIONS[direction]
            ni, nj = ci + di, cj + dj
            if self.cell_info[ni, nj, self.VISITED]:
                continue
            self.cell_info[ci, cj, direction] = 0
            self.cell_info[ni, nj, self.OPPOSITE[direction]] = 0
            self.cell_info[ni, nj, self.VISITED] = 1
            self._add_frontier((ni, nj))

        self.visit_flags = self.cell_info[:, :, self.VISITED].copy()
        self.wall_matrix = self._to_matrix(rows, cols)
        return self.wall_matrix

    def _add_frontier(self, cell):
        ci, cj = cell
        cell_rows, cell_cols = self._cells
        for direction, (di, dj) in self.DIRECTIONS.items():
            ni, nj = ci + di, cj + dj
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not self.cell_info[ni, nj, self.VISITED]:
                self.memory.append((ci, cj, direction))

    def _to_matrix(self, rows, cols) -> np.ndarray:
        cell_rows, cell_cols = self._cells
        maze = np.full((rows, cols), WALL, dtype=np.uint8)
        for i in range(cell_rows):
            for j in range(cell_cols):
                maze[2 * i + 1, 2 * j + 1] = OPEN
                if j + 1 < cell_cols and not self.cell_info[i, j, self.RIGHT]:
                    maze[2 * i + 1, 2 * j + 2] = OPEN
                if i + 1 < cell_rows and not self.cell_info[i, j, self.DOWN]:
                    maze[2 * i + 2, 2 * j + 1] = OPEN
        return maze
