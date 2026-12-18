"""Shared helpers for maze generation and search algorithms.

Conventions used throughout the project:
    * A maze is a 2D numpy.ndarray of dtype uint8 whose values are 0 (passage)
      or 1 (wall).
    * Coordinates are always [row, column].  Internally they are represented
      as (row, column) tuples of Python ints; outputs use lists [row, column].
    * Generated mazes place cells at even row/column indices; odd indices hold
      walls or the passages carved between neighbouring cells.
"""

import time
from collections import deque

import numpy as np

from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE, PASSAGE, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_int(value):
    """Return True if value is an integer (bool is rejected)."""
    return isinstance(value, (int, np.integer)) and not isinstance(
        value, (bool, np.bool_)
    )


def normalize_size(size):
    """Normalize a maze size into a (rows, cols) tuple of ints.

    Args:
        size: an int (square maze) or a [rows, cols] pair.

    Raises:
        TypeError: if the size has the wrong type.
        ValueError: if the size is negative, too small or too large.
    """
    if is_int(size):
        dims = (int(size), int(size))
    elif isinstance(size, (list, tuple, np.ndarray)) and np.ndim(size) == 1 and len(size) == 2:
        if not all(is_int(v) for v in size):
            raise TypeError(f"maze size entries must be integers, got {list(size)!r}")
        dims = (int(size[0]), int(size[1]))
    else:
        raise TypeError("maze size must be an integer or a [rows, cols] pair")

    for dim in dims:
        if dim < 0:
            raise ValueError(f"negative maze size is not allowed: {dims}")
        if dim < MIN_MAZE_SIZE:
            raise ValueError(
                f"maze dimension {dim} is too small; minimum is {MIN_MAZE_SIZE}"
            )
        if dim > MAX_MAZE_SIZE:
            raise ValueError(
                f"maze dimension {dim} is too large; maximum is {MAX_MAZE_SIZE}"
            )
    return dims


def normalize_point(point, shape=None, name="point"):
    """Convert a [row, column] coordinate into a (row, column) tuple of ints.

    Args:
        point: list, tuple or ndarray with two integer entries.
        shape: optional maze shape used for bounds checking.
        name: parameter name used in error messages.

    Raises:
        TypeError: if the point is not a pair of integers.
        ValueError: if the point is out of bounds.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}")
    row, col = point
    if not (is_int(row) and is_int(col)):
        raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    row, col = int(row), int(col)
    if shape is not None and not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape {tuple(shape)}"
        )
    return row, col


def snap_start(start_point, shape):
    """Validate a generator start point and snap it onto the cell grid.

    Cells live at even indices, so odd coordinates are rounded down to the
    nearest cell coordinate.
    """
    if start_point is None:
        start_point = (0, 0)
    row, col = normalize_point(start_point, shape, "start_point")
    max_row = ((shape[0] - 1) // 2) * 2
    max_col = ((shape[1] - 1) // 2) * 2
    return (min(row - row % 2, max_row), min(col - col % 2, max_col))


def to_maze_array(maze_matrix):
    """Convert input into a validated uint8 maze matrix.

    Raises:
        TypeError: if the input is not numeric or cannot be converted.
        ValueError: if the input is None, empty, not 2D, or has values other than 0/1.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy may raise many exception types
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(
            f"maze matrix must contain numeric values, got dtype {arr.dtype}"
        )
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix values must be only 0 (passage) or 1 (wall)")
    return arr.astype(np.uint8)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (grid, start, end) tuples."""
    grid = to_maze_array(maze_matrix)
    start = normalize_point(start_point, grid.shape, "start_point")
    end = normalize_point(end_point, grid.shape, "end_point")
    if grid[start] == WALL:
        raise ValueError(f"start point [{start[0]}, {start[1]}] lies on a wall")
    if grid[end] == WALL:
        raise ValueError(f"end point [{end[0]}, {end[1]}] lies on a wall")
    return grid, start, end


def passable_neighbors(grid, node):
    """Return the 4-connected passable neighbours of node as tuples."""
    row, col = node
    rows, cols = grid.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == PASSAGE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parents, end):
    """Rebuild a path [[r, c], ...] from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path


def make_search_result(found, path, explored, t0, error=None):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path if found else [],
        "explored_nodes_count": int(explored),
        "path_length": len(path) if found else 0,
        "search_time": time.perf_counter() - t0,
        "error": error,
    }


def reachable_cells(grid, start):
    """Return the set of passable cells reachable from start (4-connectivity)."""
    visited = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in passable_neighbors(grid, node):
            if neighbour not in visited:
                visited.add(neighbour)
                queue.append(neighbour)
    return visited


def count_components(grid):
    """Count connected regions formed by passable cells."""
    remaining = {(int(r), int(c)) for r, c in np.argwhere(grid == PASSAGE)}
    components = 0
    while remaining:
        start = next(iter(remaining))
        remaining -= reachable_cells(grid, start)
        components += 1
    return components


def find_farthest(grid, start):
    """Return the passable cell that is farthest (in steps) from start."""
    visited = {start}
    queue = deque([start])
    last = start
    while queue:
        node = queue.popleft()
        last = node
        for neighbour in passable_neighbors(grid, node):
            if neighbour not in visited:
                visited.add(neighbour)
                queue.append(neighbour)
    return last


def make_generation_result(maze, start, end, t0):
    """Build the standard generation result dictionary."""
    return {
        "maze_matrix": maze,
        "start_point": [start[0], start[1]],
        "end_point": [end[0], end[1]],
        "generation_time": time.perf_counter() - t0,
    }
