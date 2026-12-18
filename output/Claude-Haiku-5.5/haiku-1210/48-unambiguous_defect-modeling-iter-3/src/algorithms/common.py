"""Shared helpers for maze generation and search algorithms.

Conventions:
    * Maze matrices are 2-D numpy arrays of dtype uint8.
      0 denotes an open cell (path), 1 denotes a wall.
    * Coordinates are always [row, column] (lists of Python ints in outputs).
"""

from collections import deque
import time

import numpy as np

OPEN = 0
WALL = 1
MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_matrix(maze_matrix):
    """Validate a maze matrix.

    Returns:
        (uint8 numpy array, list_of_errors). The array is None when errors exist.
    """
    if maze_matrix is None:
        return None, ["maze_matrix must not be None"]
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        return None, [f"maze_matrix cannot be converted to an array: {exc}"]
    if arr.size == 0:
        return None, ["maze_matrix is empty"]
    if arr.ndim != 2:
        return None, [f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif not np.issubdtype(arr.dtype, np.number):
        return None, [f"maze_matrix must contain numeric values, got dtype {arr.dtype}"]
    if not np.all((arr == OPEN) | (arr == WALL)):
        return None, ["maze_matrix values must be only 0 (path) or 1 (wall)"]
    return arr.astype(np.uint8), []


def parse_point(point, shape, name):
    """Parse a [row, column] point inside a shape.

    Returns:
        ((row, col) tuple of ints or None, error message or None)
    """
    if point is None:
        return None, f"{name} must not be None"
    try:
        items = list(point)
    except TypeError:
        return None, f"{name} must be a sequence [row, column]"
    if len(items) != 2:
        return None, f"{name} must have exactly 2 components [row, column], got {len(items)}"
    coords = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            return None, f"{name} components must be integers, got {value!r}"
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, (f"{name} [{row}, {col}] is out of bounds for maze of "
                      f"shape ({rows}, {cols})")
    return (row, col), None


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs for a search.

    Returns:
        (array, start tuple, end tuple, error message or None)
    """
    arr, errors = validate_matrix(maze_matrix)
    if errors:
        return None, None, None, "; ".join(errors)
    start, err = parse_point(start_point, arr.shape, "start_point")
    if err:
        return None, None, None, err
    end, err = parse_point(end_point, arr.shape, "end_point")
    if err:
        return None, None, None, err
    if arr[start] == WALL:
        return None, None, None, f"start_point {list(start)} is a wall"
    if arr[end] == WALL:
        return None, None, None, f"end_point {list(end)} is a wall"
    return arr, start, end, None


def iter_neighbors(node, shape):
    """Yield the 4-connected in-bounds neighbours of node."""
    row, col = node
    rows, cols = shape
    for d_row, d_col in MOVES:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield (n_row, n_col)


def reconstruct_path(parent, end):
    """Rebuild a [row, col] path list from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def make_result(found, path, explored, elapsed, error=None):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path) if found else 0,
        "search_time": float(elapsed),
        "error": error,
    }


def failure_result(message):
    """Build a failed search result with an error message."""
    return make_result(False, [], 0, 0.0, message)


def count_open_components(arr):
    """Count 4-connected regions of open cells in a maze matrix."""
    open_mask = arr == OPEN
    visited = np.zeros(arr.shape, dtype=bool)
    components = 0
    rows, cols = arr.shape
    for r in range(rows):
        for c in range(cols):
            if open_mask[r, c] and not visited[r, c]:
                components += 1
                visited[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    current = queue.popleft()
                    for nb in iter_neighbors(current, arr.shape):
                        if open_mask[nb] and not visited[nb]:
                            visited[nb] = True
                            queue.append(nb)
    return components


def validate_size(size):
    """Validate the number of cells per side of a generated maze."""
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return int(size)


def parse_cell_start(start_point, size):
    """Parse a start point given in cell coordinates for a size x size cell grid."""
    point, err = parse_point(start_point, (size, size), "start_point")
    if err:
        raise ValueError(err)
    return point


def cell_to_matrix(cell):
    """Map a cell coordinate (row, col) to its matrix coordinate."""
    return (2 * cell[0] + 1, 2 * cell[1] + 1)


def timed_now():
    """Return a high resolution timestamp."""
    return time.perf_counter()
