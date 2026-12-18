"""Shared helpers for maze representation, validation and search."""

import numbers
import warnings

import numpy as np

from config import ALGORITHM_ALIASES, DIRECTIONS, MAX_CELLS_PER_DIMENSION, PATH, WALL


def _is_int(value):
    """Return True for integral numbers that are not booleans."""
    return isinstance(value, numbers.Integral) and not isinstance(value, (bool, np.bool_))


def normalize_algorithm_name(name):
    """Map an algorithm name or alias to its canonical name, or None if unknown."""
    if not isinstance(name, str):
        return None
    return ALGORITHM_ALIASES.get(name.strip().lower())


def validate_size(size):
    """Validate a maze size given as an int or a (rows, cols) pair of cell counts.

    Returns:
        (rows, cols) as Python ints.

    Raises:
        ValueError: for non-integer, non-positive or too large sizes.
    """
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if _is_int(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2:
        if not all(_is_int(v) for v in size):
            raise ValueError("size pair must contain integers only")
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError("size must be a positive integer or a (rows, cols) pair")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows > MAX_CELLS_PER_DIMENSION or cols > MAX_CELLS_PER_DIMENSION:
        raise ValueError(
            f"maze size {rows}x{cols} exceeds the limit of {MAX_CELLS_PER_DIMENSION} cells per dimension"
        )
    return rows, cols


def normalize_point(point, shape, name="point"):
    """Validate a [row, col] point against a matrix shape and return (row, col) ints.

    Raises:
        ValueError: if the point is missing, malformed, non-integer or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair")
    for value in point:
        if not _is_int(value):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(point[0]), int(point[1])
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a maze of shape {rows}x{cols}"
        )
    return row, col


def _is_numeric_element(value):
    """Return True if a single Python/numpy scalar is a real number (not str/None/bool-like object)."""
    if isinstance(value, (bool, np.bool_)):
        return True
    return isinstance(value, (numbers.Real, np.number)) and not isinstance(value, complex)


def check_maze_array(maze_matrix):
    """Check a maze matrix format.

    Accepted: a two-dimensional, non-empty, numeric array (or nested list) whose
    values are all 0 (path) or 1 (wall).

    Returns:
        (uint8 grid or None, error message or None). The error message describes
        the first format rule that is violated.
    """
    if maze_matrix is None:
        return None, "Invalid maze format: maze matrix must not be None"

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # ragged nested lists raise instead of silently producing objects
        try:
            arr = np.asarray(maze_matrix)
        except Exception:  # noqa: BLE001 - ragged rows, unconvertible objects, etc.
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    arr = np.asarray(maze_matrix, dtype=object)
            except Exception as exc:  # noqa: BLE001
                return None, f"Invalid maze format: maze matrix cannot be converted to an array: {exc}"
            if arr.ndim >= 1 and arr.size and arr.dtype == object:
                if not all(_is_numeric_element(v) for v in arr.ravel()):
                    return None, "Invalid maze format: maze matrix contains non-numeric data (inconsistent or non-numeric rows)"
                return None, "Invalid maze format: maze matrix rows have inconsistent lengths (not a rectangular matrix)"
            return None, "Invalid maze format: maze matrix cannot be converted to a rectangular numeric array"

    if arr.size == 0:
        return None, "Invalid maze format: maze matrix is empty"

    if arr.dtype == object:
        if not all(_is_numeric_element(v) for v in arr.ravel()):
            return None, "Invalid maze format: maze matrix contains non-numeric data (dtype object)"
        try:
            arr = arr.astype(np.float64)
        except (TypeError, ValueError) as exc:
            return None, f"Invalid maze format: maze matrix contains non-numeric data: {exc}"

    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        return None, f"Invalid maze format: maze matrix contains non-numeric data (dtype {arr.dtype})"

    if arr.ndim != 2:
        return None, (
            f"Invalid maze format: maze matrix must be a two-dimensional (2D) array, "
            f"got {arr.ndim} dimension(s)"
        )

    invalid = ~np.isin(arr, [0, 1])
    if np.any(invalid):
        return None, (
            f"Invalid maze values: maze matrix contains {int(np.sum(invalid))} value(s) other than "
            f"0 (path) and 1 (wall)"
        )
    return arr.astype(np.uint8), None


def to_grid_array(maze_matrix):
    """Return a validated uint8 maze matrix or raise ValueError."""
    grid, error = check_maze_array(maze_matrix)
    if error is not None:
        raise ValueError(error)
    return grid


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs. Returns (grid, start_tuple, end_tuple)."""
    grid = to_grid_array(maze_matrix)
    start = normalize_point(start_point, grid.shape, "start_point")
    end = normalize_point(end_point, grid.shape, "end_point")
    if grid[start] == WALL:
        raise ValueError(f"start_point {list(start)} is a wall")
    if grid[end] == WALL:
        raise ValueError(f"end_point {list(end)} is a wall")
    return grid, start, end


def neighbors(cells, row, col):
    """Return open orthogonal neighbours of (row, col) in a nested-list maze."""
    rows = len(cells)
    cols = len(cells[0])
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and cells[n_row][n_col] == PATH:
            result.append((n_row, n_col))
    return result


def flood_fill(cells, start):
    """Return the set of open cells reachable from start."""
    seen = {start}
    stack = [start]
    while stack:
        node = stack.pop()
        for nb in neighbors(cells, node[0], node[1]):
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return seen


def carve_between(grid, r1, c1, r2, c2):
    """Open two neighbouring cell centres and the wall between them in a 2R+1 grid."""
    grid[2 * r1 + 1, 2 * c1 + 1] = PATH
    grid[2 * r2 + 1, 2 * c2 + 1] = PATH
    grid[r1 + r2 + 1, c1 + c2 + 1] = PATH


def reconstruct_path(parents, start, end):
    """Build a [row, col] coordinate list from a parent map. Returns [] if unreachable."""
    if end not in parents:
        return []
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def make_result(found, path, explored, search_time, error=None):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": error,
    }
