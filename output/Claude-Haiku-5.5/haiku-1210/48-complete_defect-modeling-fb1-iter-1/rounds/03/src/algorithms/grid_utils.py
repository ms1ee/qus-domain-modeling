"""Shared grid helpers: coordinate normalization, bounds and connectivity.

Coordinates use the [row, column] convention everywhere.
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _as_int(value, name):
    """Convert a value to a Python int, rejecting bools and non-integers."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must contain integers, got {value!r}")
    return int(value)


def normalize_size(size):
    """Normalize a maze size into a (rows, cols) tuple of positive ints.

    Accepts an int (square maze) or a sequence [rows, cols].
    Raises TypeError for wrong types and ValueError for non-positive sizes.
    """
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise TypeError("size must be an integer or a sequence [rows, cols]")
        rows = _as_int(size[0], "size")
        cols = _as_int(size[1], "size")
    else:
        rows = cols = _as_int(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got [{rows}, {cols}]")
    return rows, cols


def normalize_point(point, name="point"):
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises TypeError if the value is not a 2-element integer sequence and
    ValueError if it is None.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a sequence [row, col] of two integers")
    return _as_int(point[0], name), _as_int(point[1], name)


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if point lies outside a maze of the given shape."""
    rows, cols = shape
    row, col = point
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {list(point)} is out of bounds for maze of shape ({rows}, {cols})"
        )


def has_open_neighbor(maze, cell):
    """Return True if any 4-neighbor of cell is an open (0) cell."""
    rows, cols = maze.shape
    row, col = cell
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            return True
    return False


def reachable_cells(maze, start):
    """Flood-fill from start over open cells.

    Returns a boolean numpy array marking every cell reachable from start.
    """
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    grid = maze.tolist()
    if grid[start[0]][start[1]] != 0:
        return seen
    seen[start[0], start[1]] = True
    queue = deque([(start[0], start[1])])
    while queue:
        row, col = queue.popleft()
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if (
                0 <= n_row < rows
                and 0 <= n_col < cols
                and grid[n_row][n_col] == 0
                and not seen[n_row, n_col]
            ):
                seen[n_row, n_col] = True
                queue.append((n_row, n_col))
    return seen


def count_open_components(maze):
    """Count connected regions formed by open (0) cells."""
    remaining = maze == 0
    count = 0
    while True:
        indices = np.argwhere(remaining)
        if indices.size == 0:
            break
        row, col = int(indices[0][0]), int(indices[0][1])
        region = reachable_cells(maze, (row, col))
        remaining &= ~region
        count += 1
    return count
