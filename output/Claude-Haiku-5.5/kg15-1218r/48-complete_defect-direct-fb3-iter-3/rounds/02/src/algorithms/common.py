"""Shared grid helpers for generation, solving, validation and analysis.

Coordinates are always [row, column] (or (row, column) tuples internally).
"""

from collections import deque

import numpy as np

from config import MAX_MAZE_DIMENSION, MIN_MAZE_DIMENSION, PATH, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_int_value(value):
    """Return True for Python or numpy integers, excluding booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def to_point(point, name="point"):
    """Convert a [row, column] coordinate into an (int, int) tuple.

    Raises ValueError with a descriptive message for invalid input.
    """
    if isinstance(point, np.ndarray):
        if point.ndim != 1:
            raise ValueError(f"{name} must be one-dimensional with two integers, got shape {point.shape}")
        values = point.tolist()
    elif isinstance(point, (list, tuple)):
        values = list(point)
    else:
        raise ValueError(
            f"{name} must be a list, tuple or numpy array of two integers, got {type(point).__name__}"
        )
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, column], got {len(values)}")
    row, col = values
    if not (is_int_value(row) and is_int_value(col)):
        raise ValueError(f"{name} coordinates must be integers, got {point}")
    return int(row), int(col)


def open_neighbors(grid, node):
    """Return the in-bounds, open (PATH) 4-neighbours of a node."""
    row, col = node
    rows, cols = grid.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == PATH:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parents, end):
    """Rebuild a list of [row, column] coordinates by following parent links."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def flood_fill(grid, start):
    """Return the set of open cells reachable from start (4-connectivity)."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(grid, node):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def count_components(grid):
    """Count the number of separate connected regions of open cells."""
    remaining = {(int(r), int(c)) for r, c in np.argwhere(grid == PATH).tolist()}
    components = 0
    while remaining:
        start = next(iter(remaining))
        region = flood_fill(grid, start)
        remaining -= region
        components += 1
    return components


def normalize_maze_shape(size):
    """Turn an int or (rows, cols) size into a valid odd-by-odd maze shape.

    Even dimensions are increased by one so that the cell grid is complete.
    Raises ValueError for negative, non-integer or out-of-range sizes.
    """
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("maze size must be an integer or a pair (rows, cols)")
        dims = list(size)
    else:
        dims = [size, size]
    normalized = []
    for value in dims:
        if not is_int_value(value):
            raise ValueError(f"maze size must be an integer, got {value!r}")
        if value < 0:
            raise ValueError(f"maze size must not be negative, got {value}")
        if value < MIN_MAZE_DIMENSION:
            raise ValueError(f"maze size {value} is too small; the minimum is {MIN_MAZE_DIMENSION}")
        if value > MAX_MAZE_DIMENSION:
            raise ValueError(f"maze size {value} is too large; the maximum is {MAX_MAZE_DIMENSION}")
        value = int(value)
        if value % 2 == 0:
            value += 1
        normalized.append(value)
    return normalized[0], normalized[1]


def snap_to_cell(point, shape):
    """Snap a start coordinate onto an open cell position (odd row and column).

    Raises ValueError if the point is malformed or outside the maze.
    """
    rows, cols = shape
    row, col = to_point(point, "start_point")
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"start point {[row, col]} is out of bounds for maze of shape {shape}")

    def snap(value, limit):
        if value % 2 == 1:
            return value
        if value + 1 <= limit - 2:
            return value + 1
        return value - 1

    return snap(row, rows), snap(col, cols)
