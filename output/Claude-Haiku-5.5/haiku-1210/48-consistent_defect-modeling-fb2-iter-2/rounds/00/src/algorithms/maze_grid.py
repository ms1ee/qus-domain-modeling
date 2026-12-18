"""Cell-based maze grid shared by the maze generation algorithms.

A maze of size N is an N x N matrix. Cells sit at pixel positions
offset + 2*i (for cell index i); the odd pixels between two cells are
passages (0) or walls (1). Pixels at cell positions are always paths.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Tuple

import numpy as np

from algorithms.grid_utils import Coord, MOVES, parse_coordinate

MIN_MAZE_SIZE = 3


@dataclass
class Cell:
    """State of a single maze cell."""

    visited: bool = False
    wall_top: bool = True
    wall_bottom: bool = True
    wall_left: bool = True
    wall_right: bool = True


def validate_size(size: Any) -> int:
    """Validate the maze size and return it as int."""
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise ValueError(f"size must be an integer, got {type(size).__name__}")
    if size < MIN_MAZE_SIZE:
        raise ValueError(f"size must be at least {MIN_MAZE_SIZE}, got {size}")
    return int(size)


def cell_count(size: int, offset: int) -> int:
    """Number of cells along one axis."""
    return len(range(offset, size, 2))


def _snap(value: int, offset: int, count: int) -> int:
    index = (value - offset) // 2
    index = min(max(index, 0), count - 1)
    return offset + 2 * index


def resolve_start(size: Any, offset: int, start_point: Any, default: Any) -> Coord:
    """Validate a start point and snap it onto the cell lattice.

    Raises ValueError for negative/invalid sizes and out-of-bounds starts.
    """
    size = validate_size(size)
    raw = default if start_point is None else start_point
    row, col = parse_coordinate(raw, "start_point")
    if not (0 <= row < size and 0 <= col < size):
        raise ValueError(
            f"start_point {[row, col]} is out of bounds for maze size {size}"
        )
    count = cell_count(size, offset)
    return (_snap(row, offset, count), _snap(col, offset, count))


class CellGrid:
    """Grid of cells with per-cell wall flags that converts to a maze matrix."""

    def __init__(self, size: int, offset: int) -> None:
        self.size = validate_size(size)
        self.offset = offset
        self.rows = cell_count(self.size, offset)
        self.cols = self.rows
        self.cells: List[List[Cell]] = [
            [Cell() for _ in range(self.cols)] for _ in range(self.rows)
        ]

    def index_of(self, pixel: Coord) -> Tuple[int, int]:
        """Convert an aligned pixel coordinate to a cell index."""
        return ((pixel[0] - self.offset) // 2, (pixel[1] - self.offset) // 2)

    def pixel(self, i: int, j: int) -> Coord:
        """Convert a cell index to its pixel coordinate in the matrix."""
        return (self.offset + 2 * i, self.offset + 2 * j)

    def neighbors(self, i: int, j: int) -> List[Tuple[int, int]]:
        """Return in-grid neighbouring cell indices."""
        result: List[Tuple[int, int]] = []
        for di, dj in MOVES:
            ni, nj = i + di, j + dj
            if 0 <= ni < self.rows and 0 <= nj < self.cols:
                result.append((ni, nj))
        return result

    def open_wall(self, a: Tuple[int, int], b: Tuple[int, int]) -> None:
        """Remove the wall between two adjacent cells on both sides."""
        i, j = a
        k, l = b
        if k == i - 1:
            self.cells[i][j].wall_top = False
            self.cells[k][l].wall_bottom = False
        elif k == i + 1:
            self.cells[i][j].wall_bottom = False
            self.cells[k][l].wall_top = False
        elif l == j - 1:
            self.cells[i][j].wall_left = False
            self.cells[k][l].wall_right = False
        elif l == j + 1:
            self.cells[i][j].wall_right = False
            self.cells[k][l].wall_left = False
        else:
            raise ValueError("cells must be adjacent to open a wall")

    def to_matrix(self, dtype: Any) -> np.ndarray:
        """Render the grid as a maze matrix (0 = path, 1 = wall)."""
        matrix = np.ones((self.size, self.size), dtype=dtype)
        for i in range(self.rows):
            for j in range(self.cols):
                cell = self.cells[i][j]
                r, c = self.pixel(i, j)
                matrix[r, c] = 0
                if not cell.wall_bottom and i + 1 < self.rows:
                    matrix[r + 1, c] = 0
                if not cell.wall_right and j + 1 < self.cols:
                    matrix[r, c + 1] = 0
        return matrix
