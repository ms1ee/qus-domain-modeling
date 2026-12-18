"""Shared helpers for generators, solvers, validation and analysis."""

import numpy as np

from config import DIRECTIONS, PATH_VALUE, SOLVER_ALIASES


def parse_point(point, name="point"):
    """Convert a coordinate such as [row, col] into a tuple of Python ints.

    Raises:
        ValueError: if the point is not a pair of integers.
    """
    if point is None or isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a coordinate pair [row, column], got {point!r}")
    try:
        items = list(point)
    except TypeError:
        raise ValueError(f"{name} must be a coordinate pair [row, column], got {point!r}") from None
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly 2 values [row, column], got {point!r}")
    values = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} values must be integers, got {value!r}")
        values.append(int(value))
    return values[0], values[1]


def parse_size(size):
    """Return (rows, cols) from an int or a (rows, cols) pair.

    Raises:
        ValueError: if the size is malformed or not positive.
    """
    if isinstance(size, (bool, np.bool_)):
        raise ValueError("size must be an integer or a (rows, cols) pair, got a boolean")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        try:
            items = list(size)
        except TypeError:
            raise ValueError("size must be an integer or a (rows, cols) pair") from None
        if len(items) != 2:
            raise ValueError(f"size must contain exactly 2 values (rows, cols), got {size!r}")
        dims = []
        for value in items:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"size values must be integers, got {value!r}")
            dims.append(int(value))
        rows, cols = dims
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    return rows, cols


def normalize_name(name, valid_names):
    """Return the canonical lower-case algorithm name, or None if unsupported."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower()
    key = SOLVER_ALIASES.get(key, key)
    return key if key in valid_names else None


def is_inside(shape, point):
    """Return True if (row, col) lies within a matrix of the given shape."""
    row, col = point
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def open_neighbors(maze_matrix, row, col):
    """Return in-bounds orthogonal neighbours of (row, col) that are path cells."""
    rows, cols = maze_matrix.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze_matrix[n_row, n_col] == PATH_VALUE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, node):
    """Rebuild a start-to-node path from a parent map (start maps to None)."""
    path = []
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def check_search_inputs(maze_matrix, start_point, end_point):
    """Validate a maze and search endpoints.

    Returns:
        (error_message_or_None, start_tuple_or_None, end_tuple_or_None)
    """
    from maze_validator import MazeValidator  # local import avoids circular import

    report = MazeValidator().validate(maze_matrix)
    if not report["valid"]:
        return "Invalid maze: " + report["error_message"], None, None
    try:
        start = parse_point(start_point, "start_point")
        end = parse_point(end_point, "end_point")
    except ValueError as exc:
        return str(exc), None, None
    for name, point in (("start_point", start), ("end_point", end)):
        if not is_inside(maze_matrix.shape, point):
            return (f"{name} {list(point)} is out of bounds for maze of shape "
                    f"{maze_matrix.shape}"), None, None
        if maze_matrix[point] != PATH_VALUE:
            return f"{name} {list(point)} is a wall, not a path cell", None, None
    return None, start, end


def to_coord_list(points):
    """Convert an iterable of (row, col) pairs into a list of [int, int] lists."""
    return [[int(row), int(col)] for row, col in points]


def make_search_result(algorithm, found, path, explored, search_time,
                       path_length=None, error=None):
    """Build the standard result dictionary returned by every solver."""
    path_list = to_coord_list(path)
    if path_length is None:
        path_length = len(path_list) if found else 0
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(search_time),
        "error": error,
    }
