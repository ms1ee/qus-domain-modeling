"""Shared helpers and base class for maze generation algorithms.

The maze matrix has shape (rows, cols). Cells live at even indices
(grid = 2 * cell); odd indices hold passages or walls between cells.
"""

import random
import time

import numpy as np

from maze_validator import normalize_point

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_DIMENSION = 3


def normalize_size(size):
    """Return (rows, cols) from an int or a (rows, cols) pair."""
    if isinstance(size, (int, np.integer)) and not isinstance(size, bool):
        rows = cols = size
    elif isinstance(size, (list, tuple)) and len(size) == 2:
        rows, cols = size
    else:
        raise TypeError(f"size must be an int or a (rows, cols) pair, got {size!r}")
    for name, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"maze {name} must be an integer, got {value!r}")
    rows, cols = int(rows), int(cols)
    if rows < 0 or cols < 0:
        raise ValueError(f"maze size cannot be negative, got {(rows, cols)}")
    if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_DIMENSION}x"
            f"{MIN_MAZE_DIMENSION}, got {(rows, cols)}"
        )
    return rows, cols


def cell_grid_shape(rows, cols):
    """Return the number of cells (cell_rows, cell_cols) for a maze shape."""
    return (rows + 1) // 2, (cols + 1) // 2


def resolve_start_cell(start_point, rows, cols):
    """Map a start coordinate to the cell that contains it (rounded down to even)."""
    if start_point is None:
        start_point = [0, 0]
    point, error = normalize_point(start_point, (rows, cols), "Start point")
    if error:
        raise ValueError(error)
    return point[0] // 2, point[1] // 2


class BaseMazeGenerator:
    """Common state and helpers shared by DFS and PRIM generators."""

    algorithm_name = "base"

    def __init__(self, size, start_point=None, seed=None):
        self.rows, self.cols = normalize_size(size)
        self.size = (self.rows, self.cols)
        self.cell_rows, self.cell_cols = cell_grid_shape(self.rows, self.cols)
        self.start_cell = resolve_start_cell(start_point, self.rows, self.cols)
        self.start_point = [2 * self.start_cell[0], 2 * self.start_cell[1]]
        self.end_point = [2 * (self.cell_rows - 1), 2 * (self.cell_cols - 1)]
        self.rng = random.Random(seed)
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self):
        """Generate a maze and return a dict with generation statistics."""
        began = time.perf_counter()
        self.maze_map = np.ones((self.rows, self.cols), dtype=np.uint8)
        self.maze_state = np.zeros((self.cell_rows, self.cell_cols), dtype=bool)
        self.memory = []
        self._build()
        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": self.maze_map,
            "generation_time": float(elapsed),
            "start_point": list(self.start_point),
            "end_point": list(self.end_point),
        }

    def _build(self):
        raise NotImplementedError

    def open_cell(self, cell):
        """Mark a cell as visited and open its grid position."""
        row, col = cell
        self.maze_state[row, col] = True
        self.maze_map[2 * row, 2 * col] = 0

    def carve_passage(self, cell_a, cell_b):
        """Open the wall between two adjacent cells."""
        wall_row = cell_a[0] + cell_b[0]
        wall_col = cell_a[1] + cell_b[1]
        self.maze_map[wall_row, wall_col] = 0

    def cell_neighbors(self, cell):
        """Return in-bounds adjacent cells (two grid steps apart)."""
        row, col = cell
        result = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < self.cell_rows and 0 <= n_col < self.cell_cols:
                result.append((n_row, n_col))
        return result
