"""Grid preparation helpers shared by the maze generation algorithms.

Mazes are built on a grid where cells sit at even row/column indices and odd
indices hold either walls or passages between neighbouring cells.
"""

from typing import Tuple

import numpy as np

CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def snap_to_cell(start_point: Tuple[int, int]) -> Tuple[int, int]:
    """Snap a coordinate down to the nearest cell position (even row and column)."""
    r, c = start_point
    return (r - r % 2, c - c % 2)


def prepare_grid(rows: int, cols: int, start_point: Tuple[int, int]) -> Tuple[np.ndarray, Tuple[int, int]]:
    """Create an all-wall maze of shape (rows, cols) with the start cell opened.

    Returns:
        (maze, start_cell) where maze is a uint8 array and start_cell is the
        snapped start coordinate actually used for generation.
    """
    maze = np.ones((rows, cols), dtype=np.uint8)
    start_cell = snap_to_cell(start_point)
    maze[start_cell[0], start_cell[1]] = 0
    return maze, start_cell
