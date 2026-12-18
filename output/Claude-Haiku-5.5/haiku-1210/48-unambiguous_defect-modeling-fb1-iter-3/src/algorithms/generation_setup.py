"""Shared setup for maze generators: size and start point conversion.

Layout: the returned maze is a `size x size` matrix. Cells sit at even
matrix coordinates (0, 2, 4, ...), and the odd positions between them are
passages or walls. There are `cells = (size + 1) // 2` cells per side. The
start point is a matrix coordinate; if it lies on a cell (both coordinates
even), it is returned unchanged.
"""
from __future__ import annotations

import numbers
from typing import Any, Tuple

from utils.grid_utils import Coord, to_coordinate

MIN_SIZE = 3


def prepare_generation(size: Any, start_point: Any) -> Tuple[int, int, Coord]:
    """Validate generator arguments.

    Args:
        size: matrix side length (integer >= 3).
        start_point: [row, col] in matrix coordinates, default [0, 0].

    Returns:
        (matrix_size, cells_per_side, start_cell) where start_cell is the cell
        index containing the requested start point.
    """
    if isinstance(size, bool) or not isinstance(size, numbers.Integral):
        raise TypeError(f"size must be an integer, got {size!r}")
    size = int(size)
    if size < MIN_SIZE:
        raise ValueError(f"size must be an integer >= {MIN_SIZE}, got {size}")
    if start_point is None:
        start_point = [0, 0]
    row, col = to_coordinate(start_point)
    if not (0 <= row < size and 0 <= col < size):
        raise ValueError(
            f"start_point [{row}, {col}] is out of bounds for maze of size {size}x{size}"
        )
    cells = (size + 1) // 2
    cell = (min(row // 2, cells - 1), min(col // 2, cells - 1))
    return size, cells, cell


def cell_origin(row: int, col: int) -> Coord:
    """Matrix coordinate of a cell index (cells live at even coordinates)."""
    return 2 * row, 2 * col
