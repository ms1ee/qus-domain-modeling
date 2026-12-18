"""Helpers shared by the maze generators.

Layout: a maze of ``size`` x ``size`` matrix elements contains
``size // 2`` cells per side. Cell (i, j) lives at matrix position
(2*i + 1, 2*j + 1); even matrix indices are walls between cells.
"""

from __future__ import annotations

import numbers
from typing import List

from algorithms.base_solver import normalize_point

MIN_SIZE = 3


def resolve_size(size) -> int:
    """Validate the maze size and return it as int.

    Raises:
        TypeError: if size is not an integer.
        ValueError: if size is smaller than MIN_SIZE.
    """
    if isinstance(size, bool) or not isinstance(size, numbers.Integral):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    size = int(size)
    if size < MIN_SIZE:
        raise ValueError(f"size must be at least {MIN_SIZE}, got {size}")
    return size


def cell_count(size: int) -> int:
    """Number of cells along one side of the maze."""
    return size // 2


def resolve_start_point(size: int, start_point) -> List[int]:
    """Validate a start point and snap it to the containing cell.

    Returns the matrix coordinate [row, column] of that cell.

    Raises:
        ValueError: if the point is malformed or out of bounds.
    """
    point = normalize_point(start_point)
    if point is None:
        raise ValueError("start_point must be a [row, column] pair of integers")
    row, col = point
    if not (0 <= row < size and 0 <= col < size):
        raise ValueError(
            f"start_point {[row, col]} is out of bounds for maze size {size}"
        )
    cells = cell_count(size)
    cell_row = min(row // 2, cells - 1)
    cell_col = min(col // 2, cells - 1)
    return [2 * cell_row + 1, 2 * cell_col + 1]
