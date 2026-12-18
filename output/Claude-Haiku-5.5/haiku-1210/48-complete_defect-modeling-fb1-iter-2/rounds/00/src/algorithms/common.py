"""Shared helpers for maze generation, solving and validation.

Coordinate convention: every coordinate is a [row, column] pair.
Maze matrices use 0 for open passages and 1 for walls.
"""

import itertools  # noqa: F401  (kept for potential extensions)
from collections import deque

import numpy as np

STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_int(value):
    """Return True if value is an integer (booleans are rejected)."""
    return isinstance(value, (int, np.integer)) and not isinstance(
        value, (bool, np.bool_)
    )


def parse_size(size):
    """Parse a maze size given as a positive int or a (rows, cols) pair.

    Raises:
        ValueError: if the size is malformed or not positive.
    """
    if is_int(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2 and all(
        is_int(v) for v in size
    ):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError(
            "size must be a positive integer or a pair of positive integers (rows, cols)"
        )
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    return rows, cols


def parse_point(point, rows, cols, name="point"):
    """Parse a [row, col] coordinate and check that it lies inside the maze.

    Returns:
        A tuple (row, col) of Python ints.

    Raises:
        ValueError: with a descriptive message on any invalid input.
    """
    if point is None or isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a coordinate pair [row, col]")
    try:
        items = list(point)
    except TypeError:
        raise ValueError(f"{name} must be a coordinate pair [row, col]") from None
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, col]")
    if not all(is_int(v) for v in items):
        raise ValueError(f"{name} coordinates must be integers, got {items}")
    row, col = int(items[0]), int(items[1])
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return row, col


def to_matrix(maze_matrix):
    """Convert input to a validated uint8 maze matrix.

    Raises:
        ValueError: if the input is None, empty, not 2-D, non-numeric or
            contains values other than 0 and 1.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy may raise several exception types
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from None
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(
            f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
        )
    if arr.dtype.kind not in "biuf":
        raise ValueError(
            f"maze matrix must contain numeric values, got dtype {arr.dtype}"
        )
    if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
        raise ValueError("maze matrix contains non-finite values")
    if not np.all((arr == 0) | (arr == 1)):
        raise ValueError("maze matrix values must be only 0 (open) or 1 (wall)")
    return arr.astype(np.uint8)


def parse_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze, start and end for a search.

    Returns:
        (matrix, start, end) where start and end are (row, col) tuples.

    Raises:
        ValueError: on any invalid input.
    """
    matrix = to_matrix(maze_matrix)
    rows, cols = matrix.shape
    start = parse_point(start_point, rows, cols, "start_point")
    end = parse_point(end_point, rows, cols, "end_point")
    if matrix[start] == 1:
        raise ValueError(f"start_point {list(start)} is a wall")
    if matrix[end] == 1:
        raise ValueError(f"end_point {list(end)} is a wall")
    return matrix, start, end


def open_neighbors(matrix, node):
    """Yield the 4-connected open neighbours of node."""
    rows, cols = matrix.shape
    row, col = node
    for d_row, d_col in STEPS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and matrix[n_row, n_col] == 0:
            yield (n_row, n_col)


def bfs_order(matrix, start):
    """Return the list of open cells reachable from start in BFS order."""
    visited = {start}
    queue = deque([start])
    order = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for nb in open_neighbors(matrix, node):
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)
    return order


def reachable_count(matrix, start):
    """Return how many open cells are reachable from start."""
    return len(bfs_order(matrix, start))


def farthest_point(matrix, start):
    """Return the open cell farthest (in steps) from start."""
    order = bfs_order(matrix, start)
    return order[-1] if order else start


def is_fully_connected(matrix):
    """Return True if every open cell is reachable from every other open cell."""
    opens = np.argwhere(matrix == 0)
    if len(opens) == 0:
        return False
    start = (int(opens[0][0]), int(opens[0][1]))
    return reachable_count(matrix, start) == len(opens)


def reconstruct_path(parent, end):
    """Rebuild the path from start to end using a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_result(found, path, explored, elapsed):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": [[int(r), int(c)] for r, c in path],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
