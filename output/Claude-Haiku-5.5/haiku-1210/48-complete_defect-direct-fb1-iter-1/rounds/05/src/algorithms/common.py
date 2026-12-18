"""Shared helpers for maze generation and maze search algorithms."""

import numbers
import re

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_algorithm_name(name):
    """Normalize an algorithm name, e.g. "A*", "a_star", "AStar" -> "astar".

    Returns None if the input is not a string.
    """
    if not isinstance(name, str):
        return None
    text = name.strip().lower().replace("*", "star")
    return re.sub(r"[^a-z0-9]", "", text)


def check_maze_matrix(maze_matrix):
    """Return an error message if maze_matrix is not a valid maze, otherwise None."""
    if maze_matrix is None:
        return "maze_matrix is None"
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
    if maze_matrix.dtype.kind not in "biuf":
        return f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}"
    if not np.all(np.isin(maze_matrix, (0, 1))):
        return "maze_matrix values must be only 0 (open path) or 1 (wall)"
    return None


def _is_plain_int(value):
    return isinstance(value, (numbers.Integral, np.integer)) and not isinstance(
        value, (bool, np.bool_)
    )


def parse_size(size):
    """Parse a maze size given as an int or a (rows, cols) pair.

    Returns ((rows, cols), None) on success or (None, message) on failure.
    """
    if isinstance(size, (bool, np.bool_)):
        return None, "size must be an integer or a (rows, cols) pair, got bool"
    if _is_plain_int(size):
        rows = cols = int(size)
    else:
        try:
            seq = list(size)
        except TypeError:
            return None, (
                f"size must be an integer or a (rows, cols) pair, got {type(size).__name__}"
            )
        if len(seq) != 2 or not all(_is_plain_int(v) for v in seq):
            return None, f"size must be an integer or a pair of integers, got {size!r}"
        rows, cols = int(seq[0]), int(seq[1])
    if rows < 1 or cols < 1:
        return None, f"maze size must be positive, got rows={rows}, cols={cols}"
    return (rows, cols), None


def parse_point(point, shape, name="point"):
    """Parse a [row, column] coordinate and check it lies inside ``shape``.

    Returns ((row, col), None) on success or (None, message) on failure.
    """
    if point is None:
        return None, f"{name} is missing"
    if isinstance(point, (str, bytes, dict)):
        return None, f"{name} must be a [row, column] pair, got {type(point).__name__}"
    try:
        seq = list(point)
    except TypeError:
        return None, f"{name} must be a [row, column] pair, got {type(point).__name__}"
    if len(seq) != 2:
        return None, f"{name} must contain exactly 2 values [row, column], got {len(seq)}"
    coords = []
    for value in seq:
        if not _is_plain_int(value):
            return None, f"{name} coordinates must be integers, got {value!r}"
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, (
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return (row, col), None


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns (start, end, error). On success error is None.
    """
    error = check_maze_matrix(maze_matrix)
    if error is not None:
        return None, None, error
    start, error = parse_point(start_point, maze_matrix.shape, "start_point")
    if error is not None:
        return None, None, error
    end, error = parse_point(end_point, maze_matrix.shape, "end_point")
    if error is not None:
        return None, None, error
    if maze_matrix[start] != 0:
        return None, None, f"start_point [{start[0]}, {start[1]}] is a wall"
    if maze_matrix[end] != 0:
        return None, None, f"end_point [{end[0]}, {end[1]}] is a wall"
    return start, end, None


def open_neighbors(open_mask, row, col):
    """Yield the (row, col) tuples of open cells adjacent to (row, col)."""
    rows, cols = open_mask.shape
    for dr, dc in DIRECTIONS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
            yield (nr, nc)


def reconstruct_path(parent, start, end):
    """Rebuild the path start -> end from a parent mapping, as [row, col] lists."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def build_result(found, path, explored, elapsed, error=None):
    """Build the standard solver result dictionary.

    path_length is the number of coordinates in the returned path
    (equal to len(path)), and 0 when no path was found.
    """
    path = path if found else []
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }
