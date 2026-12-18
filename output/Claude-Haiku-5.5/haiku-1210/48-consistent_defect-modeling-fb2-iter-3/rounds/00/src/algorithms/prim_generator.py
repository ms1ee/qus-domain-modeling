"""Prim's algorithm maze generation.

Cells sit at odd row/column indices (the outer border stays wall). Each cell
is described by a depth-3 vector: [visited flag, right wall, bottom wall],
where a wall value of 1 means closed and 0 means open. The left and top walls
of a cell are the right and bottom walls of its neighbours.
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import PATH_VALUE, WALL_VALUE, normalize_point, parse_size

Cell = Tuple[int, int]
DEFAULT_START: Tuple[int, int] = (1, 1)


class PrimGenerator:
    """Randomised Prim maze builder driven by a frontier memory list."""

    def __init__(self, rows: int, cols: int, rng: Optional[random.Random] = None) -> None:
        self.rows = rows
        self.cols = cols
        self.cell_rows = rows // 2
        self.cell_cols = cols // 2
        self.rng = rng if rng is not None else random.Random()
        self.wall_vector = np.zeros((self.cell_rows, self.cell_cols, 3), dtype=np.uint8)
        self.wall_vector[:, :, 1] = 1
        self.wall_vector[:, :, 2] = 1
        self.memory: List[Tuple[Cell, Cell]] = []  # frontier walls (candidate edges)
        self.opened_walls: List[Tuple[Cell, Cell]] = []

    def _is_visited(self, cell: Cell) -> bool:
        return bool(self.wall_vector[cell[0], cell[1], 0])

    def _add_frontier(self, cell: Cell) -> None:
        row, col = cell
        for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            n_row, n_col = row + d_row, col + d_col
            if (
                0 <= n_row < self.cell_rows
                and 0 <= n_col < self.cell_cols
                and not self._is_visited((n_row, n_col))
            ):
                self.memory.append(((row, col), (n_row, n_col)))

    def _open_wall(self, a: Cell, b: Cell) -> None:
        if a[0] == b[0]:
            self.wall_vector[a[0], min(a[1], b[1]), 1] = 0
        else:
            self.wall_vector[min(a[0], b[0]), a[1], 2] = 0
        self.opened_walls.append((a, b))

    def generate(self, start_cell: Cell) -> np.ndarray:
        """Build the wall vector from ``start_cell`` and return the maze matrix."""
        self.wall_vector[start_cell[0], start_cell[1], 0] = 1
        self._add_frontier(start_cell)
        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            a, b = self.memory.pop()
            if self._is_visited(b):
                continue
            self._open_wall(a, b)
            self.wall_vector[b[0], b[1], 0] = 1
            self._add_frontier(b)
        return self.to_maze()

    def to_maze(self) -> np.ndarray:
        """Convert the wall vector into a standard int32 maze matrix."""
        maze = np.full((self.rows, self.cols), WALL_VALUE, dtype=np.int32)
        for i in range(self.cell_rows):
            for j in range(self.cell_cols):
                maze[2 * i + 1, 2 * j + 1] = PATH_VALUE
                if j + 1 < self.cell_cols and self.wall_vector[i, j, 1] == 0:
                    maze[2 * i + 1, 2 * j + 2] = PATH_VALUE
                if i + 1 < self.cell_rows and self.wall_vector[i, j, 2] == 0:
                    maze[2 * i + 2, 2 * j + 1] = PATH_VALUE
        return maze


def _snap_to_odd(value: int, limit: int) -> int:
    if value % 2 == 1:
        return value
    if value + 1 < limit:
        return value + 1
    return value - 1


def normalize_start(start_point: Any, shape: Tuple[int, int]) -> Tuple[int, int]:
    """Snap a start coordinate onto the odd-indexed cell grid."""
    row, col = normalize_point(start_point, shape, "start_point")
    return _snap_to_odd(row, shape[0]), _snap_to_odd(col, shape[1])


def end_cell(rows: int, cols: int, start: Tuple[int, int]) -> Tuple[int, int]:
    """Bottom-right cell, unless it coincides with the start."""
    end = (2 * (rows // 2 - 1) + 1, 2 * (cols // 2 - 1) + 1)
    if end == start:
        end = (1, 1)
    return end


def generate_prim_maze(
    size: Any, start_point: Any = None, seed: Optional[int] = None
) -> Dict[str, Any]:
    """Generate a Prim maze.

    Returns a dict with keys: maze_matrix (int32, 0 path / 1 wall), start_point,
    end_point ([row, col] lists), generation_time (seconds), size, algorithm.
    """
    rows, cols = parse_size(size)
    raw_start = DEFAULT_START if start_point is None else start_point
    start = normalize_start(raw_start, (rows, cols))
    rng = random.Random(seed)

    began = time.perf_counter()
    generator = PrimGenerator(rows, cols, rng)
    maze = generator.generate(((start[0] - 1) // 2, (start[1] - 1) // 2))
    elapsed = time.perf_counter() - began

    end = end_cell(rows, cols, start)
    return {
        "maze_matrix": maze,
        "start_point": [start[0], start[1]],
        "end_point": [end[0], end[1]],
        "generation_time": float(elapsed),
        "size": [rows, cols],
        "algorithm": "prim",
    }
