"""Prim's algorithm maze generation.

Cells are stored in a cell_vector grid; each entry is a list
[visited, north_wall, south_wall, east_wall, west_wall]. Cells sit at odd
matrix coordinates (2*i+1, 2*j+1) in the final maze.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

from algorithms.base import Point, farthest_open_cell

_DELTAS = ((-1, 0), (1, 0), (0, 1), (0, -1))  # north, south, east, west
_OPPOSITE = (1, 0, 3, 2)


class PrimMazeGenerator:
    """Generates mazes by randomly opening walls of the growing frontier."""

    def __init__(self, rng: Optional[np.random.Generator] = None) -> None:
        self.rng: np.random.Generator = rng if rng is not None else np.random.default_rng()
        self.cell_vector: List[List[List[bool]]] = []
        self.memory: List[Tuple[int, int, int]] = []

    def _add_walls(self, row: int, col: int, cell_rows: int, cell_cols: int) -> None:
        for direction, (d_row, d_col) in enumerate(_DELTAS):
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
                self.memory.append((row, col, direction))

    def generate(
        self, size: Tuple[int, int], start_point: Point
    ) -> Tuple[np.ndarray, List[int], List[int]]:
        """Generate a maze.

        Returns (maze_matrix int32 with 0=path and 1=wall, start, end).
        """
        rows, cols = size
        cell_rows = rows // 2
        cell_cols = cols // 2
        if cell_rows < 1 or cell_cols < 1:
            raise ValueError("maze size is too small for Prim generation")

        self.cell_vector = [
            [[False, True, True, True, True] for _ in range(cell_cols)]
            for _ in range(cell_rows)
        ]

        start_row = min(max((int(start_point[0]) - 1) // 2, 0), cell_rows - 1)
        start_col = min(max((int(start_point[1]) - 1) // 2, 0), cell_cols - 1)

        self.cell_vector[start_row][start_col][0] = True
        self.memory = []
        self._add_walls(start_row, start_col, cell_rows, cell_cols)

        while self.memory:
            idx = int(self.rng.integers(len(self.memory)))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            row, col, direction = self.memory.pop()
            d_row, d_col = _DELTAS[direction]
            n_row, n_col = row + d_row, col + d_col
            if self.cell_vector[n_row][n_col][0]:
                continue
            # Open the wall between the two cells on both sides.
            self.cell_vector[row][col][1 + direction] = False
            self.cell_vector[n_row][n_col][1 + _OPPOSITE[direction]] = False
            self.cell_vector[n_row][n_col][0] = True
            self._add_walls(n_row, n_col, cell_rows, cell_cols)

        maze = self._to_maze(rows, cols, cell_rows, cell_cols)
        start = [2 * start_row + 1, 2 * start_col + 1]
        end = list(farthest_open_cell(maze, (start[0], start[1])))
        return maze, start, end

    def _to_maze(self, rows: int, cols: int, cell_rows: int, cell_cols: int) -> np.ndarray:
        """Convert the wall-status cell vector into a standard maze matrix."""
        maze = np.ones((rows, cols), dtype=np.int32)
        for i in range(cell_rows):
            for j in range(cell_cols):
                cell = self.cell_vector[i][j]
                maze[2 * i + 1, 2 * j + 1] = 0
                if not cell[1]:
                    maze[2 * i, 2 * j + 1] = 0
                if not cell[2]:
                    maze[2 * i + 2, 2 * j + 1] = 0
                if not cell[3]:
                    maze[2 * i + 1, 2 * j + 2] = 0
                if not cell[4]:
                    maze[2 * i + 1, 2 * j] = 0
        return maze
