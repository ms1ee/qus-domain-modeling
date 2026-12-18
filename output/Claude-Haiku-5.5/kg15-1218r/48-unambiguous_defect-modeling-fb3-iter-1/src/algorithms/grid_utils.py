"""Shared grid helpers used by generators, solvers, and validators.

Conventions:
    * Maze matrices are 2-D numpy arrays. Value 0 is an open path cell and
      value 1 is a wall. The stored dtype is uint8.
    * All coordinates use [row, column] order.
    * Internally coordinates are tuples of Python ints; public results use lists.
"""

from __future__ import annotations

import numbers
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def check_matrix(maze_matrix):
    """Validate the structure of a maze matrix.

    Returns:
        (array, errors): array is a uint8 numpy array when valid, otherwise None.
        errors is a list of human readable error strings (empty when valid).
    """
    if maze_matrix is None:
        return None, ["maze matrix is None"]
    if isinstance(maze_matrix, (str, bytes, dict, set)):
        return None, [
            "maze matrix must be an array-like object, got "
            f"{type(maze_matrix).__name__}"
        ]
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        return None, [f"maze matrix cannot be converted to an array: {exc}"]
    if arr.dtype.kind not in "biuf":
        return None, [f"maze matrix must contain numeric values, got dtype {arr.dtype}"]
    if arr.size == 0:
        return None, ["maze matrix is empty"]
    if arr.ndim != 2:
        return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions"]
    if not np.isin(arr, (0, 1)).all():
        return None, ["maze matrix values must be only 0 (path) or 1 (wall)"]
    return arr.astype(np.uint8), []


def check_point(point, shape, name):
    """Validate a [row, col] coordinate against a matrix shape.

    Returns:
        (point_tuple, errors): point_tuple is (row, col) of Python ints or None.
    """
    if point is None:
        return None, [f"{name} is required"]
    if not isinstance(point, (list, tuple, np.ndarray)):
        return None, [f"{name} must be a list, tuple or numpy array of [row, col]"]
    if len(point) != 2:
        return None, [f"{name} must contain exactly two values [row, col]"]
    values = []
    for value in point:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Integral):
            return None, [f"{name} coordinates must be integers"]
        values.append(int(value))
    row, col = values
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, [
            f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
        ]
    return (row, col), []


def check_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and both endpoints for a search.

    Returns:
        (array, start, end, errors)
    """
    arr, errors = check_matrix(maze_matrix)
    if arr is None:
        return None, None, None, errors
    start, start_errors = check_point(start_point, arr.shape, "start_point")
    end, end_errors = check_point(end_point, arr.shape, "end_point")
    errors = list(errors) + start_errors + end_errors
    if start is not None and arr[start] == 1:
        errors.append(f"start_point {list(start)} is a wall cell")
    if end is not None and arr[end] == 1:
        errors.append(f"end_point {list(end)} is a wall cell")
    return arr, start, end, errors


def open_neighbors(maze, row, col):
    """Yield the open (0) 4-neighbours of a cell."""
    rows, cols = maze.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            yield (n_row, n_col)


def count_open_regions(maze):
    """Count connected regions of open cells in a maze matrix."""
    visited = np.zeros(maze.shape, dtype=bool)
    regions = 0
    for row, col in np.argwhere(maze == 0):
        start = (int(row), int(col))
        if visited[start]:
            continue
        regions += 1
        visited[start] = True
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbour in open_neighbors(maze, *current):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    queue.append(neighbour)
    return regions


def bfs_distances(maze, start):
    """Return a dict mapping every reachable open cell to its step distance from start."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbour in open_neighbors(maze, *current):
            if neighbour not in distances:
                distances[neighbour] = distances[current] + 1
                queue.append(neighbour)
    return distances


def reconstruct_path(parent, start, end):
    """Rebuild a [row, col] coordinate list from a parent map."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return [[int(row), int(col)] for row, col in path]


def build_search_result(found, path, explored, elapsed):
    """Create the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def normalize_size(size):
    """Normalise a (rows, cols) size.

    Even dimensions are increased by one so that the outer border can be walls,
    and dimensions below 3 are raised to 3.

    Raises:
        TypeError: when size is not a pair of integers.
        ValueError: when size is malformed or non-positive.
    """
    if isinstance(size, (str, bytes)) or not isinstance(size, (list, tuple, np.ndarray)):
        raise ValueError("size must be a (rows, cols) pair")
    if len(size) != 2:
        raise ValueError("size must be a (rows, cols) pair")
    dims = []
    for value in size:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Integral):
            raise TypeError("size values must be integers")
        if value <= 0:
            raise ValueError(f"maze size must be positive, got {int(value)}")
        dims.append(int(value))
    return tuple(max(3, d + 1 if d % 2 == 0 else d) for d in dims)


def cell_dims(rows, cols):
    """Return the number of logical cells (cell_rows, cell_cols) for a matrix shape."""
    return (rows - 1) // 2, (cols - 1) // 2


def cell_to_matrix(cell):
    """Map a logical cell coordinate to its matrix coordinate."""
    return (2 * cell[0] + 1, 2 * cell[1] + 1)


def cell_neighbors(cell, cell_rows, cell_cols):
    """Yield in-bounds logical neighbours of a cell (two matrix steps away)."""
    row, col = cell
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
            yield (n_row, n_col)


def build_generation_result(maze, start_cell, cell_rows, cell_cols, elapsed):
    """Create the standard generation result dictionary."""
    end_cell = (cell_rows - 1, cell_cols - 1)
    start_m = cell_to_matrix(start_cell)
    end_m = cell_to_matrix(end_cell)
    return {
        "maze_matrix": maze.copy(),
        "generation_time": float(elapsed),
        "start_point": [int(start_m[0]), int(start_m[1])],
        "end_point": [int(end_m[0]), int(end_m[1])],
    }
