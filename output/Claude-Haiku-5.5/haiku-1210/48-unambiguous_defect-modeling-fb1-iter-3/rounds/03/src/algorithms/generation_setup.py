"""Shared setup for maze generators: size and start point conversion.

The requested `size` is the side length of the returned maze matrix. Mazes are
carved on a cell grid of `size // 2` cells per side (matrix side
`2 * cells + 1`) and cropped to `size x size`. The cropped row/column is always
border wall, so connectivity is preserved.
"""
from __future__ import annotations

import numbers
from typing import Any, Tuple

import numpy as np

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
    cells = size // 2
    cell = (min(row // 2, cells - 1), min(col // 2, cells - 1))
    return size, cells, cell


def crop_to_size(full: np.ndarray, size: int) -> np.ndarray:
    """Crop a carved full-grid maze to size x size (uint8 copy)."""
    return np.ascontiguousarray(full[:size, :size]).astype(np.uint8)
