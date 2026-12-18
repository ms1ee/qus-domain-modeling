"""Shared grid helpers used by generators, solvers, validators and analysis.

Coordinate convention: every point is a [row, column] pair. Internally tuples
(row, column) of Python ints are used; public results convert them to lists.
Maze convention: 0 = open path cell, 1 = wall.
"""

from collections import deque

import numpy as np

from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE, PATH_VALUE, WALL_VALUE

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_maze_array(maze_matrix):
    """Convert input into a 2-D uint8 maze array with values 0 and 1.

    Returns:
        (array, error): array is None when error is not None.
    """
    if maze_matrix is None:
        return None, "maze matrix is None"
    if isinstance(maze_matrix, (str, bytes, dict)):
        return None, "maze matrix must be a numpy.ndarray or a nested list of numbers"
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # ragged or unconvertible input
        return None, f"maze matrix cannot be converted to an array: {exc}"
    if arr.size == 0:
        return None, "maze matrix is empty"
    if arr.ndim != 2:
        return None, f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
    if arr.dtype.kind not in "iuf":
        return None, f"maze matrix must contain numeric values, got dtype '{arr.dtype}'"
    if not np.all(np.isfinite(arr)):
        return None, "maze matrix contains NaN or infinite values"
    if not np.all((arr == PATH_VALUE) | (arr == WALL_VALUE)):
        return None, "maze matrix may only contain 0 (path) and 1 (wall) values"
    return arr.astype(np.uint8), None


def parse_point(point, name="point"):
    """Parse a [row, column] pair of integers.

    Returns:
        (tuple(row, column), error): tuple is None when error is not None.
    """
    if point is None:
        return None, f"{name} must not be None"
    if isinstance(point, (str, bytes, dict)):
        return None, f"{name} must be a [row, column] pair"
    try:
        items = list(point)
    except TypeError:
        return None, f"{name} must be a [row, column] pair"
    if len(items) != 2:
        return None, f"{name} must contain exactly two values [row, column], got {len(items)}"
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            return None, f"{name} coordinates must be integers, got {value!r}"
    return (int(items[0]), int(items[1])), None


def in_bounds(point, shape):
    """Return True when point lies inside a grid of the given shape."""
    return 0 <= point[0] < shape[0] and 0 <= point[1] < shape[1]


def prepare_solver_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns:
        (array, start, end, error): error is None on success.
    """
    arr, error = to_maze_array(maze_matrix)
    if error:
        return None, None, None, error
    start, error = parse_point(start_point, "start_point")
    if error:
        return None, None, None, error
    end, error = parse_point(end_point, "end_point")
    if error:
        return None, None, None, error
    for point, name in ((start, "start_point"), (end, "end_point")):
        if not in_bounds(point, arr.shape):
            return None, None, None, (
                f"{name} {list(point)} is out of bounds for maze of shape {arr.shape}"
            )
        if arr[point[0], point[1]] == WALL_VALUE:
            return None, None, None, f"{name} {list(point)} is a wall cell"
    return arr, start, end, None


def open_neighbors(arr, node):
    """Yield the open (path) orthogonal neighbours of node."""
    row, col = node
    rows, cols = arr.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and arr[n_row, n_col] == PATH_VALUE:
            yield (n_row, n_col)


def reconstruct_path(parent, end):
    """Rebuild the path from start to end using a parent map (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_search_result(found, path, explored, elapsed, error=None):
    """Build the standard result dictionary returned by all solvers."""
    return {
        "found_solution": bool(found),
        "path": [[int(r), int(c)] for r, c in path],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }


def bfs_distances(arr, start):
    """Return a dict mapping every node reachable from start to its step distance."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in open_neighbors(arr, node):
            if neighbor not in distances:
                distances[neighbor] = distances[node] + 1
                queue.append(neighbor)
    return distances


def count_open_regions(arr):
    """Count the connected regions formed by open cells."""
    seen = set()
    regions = 0
    for row, col in np.argwhere(arr == PATH_VALUE):
        start = (int(row), int(col))
        if start in seen:
            continue
        regions += 1
        seen.add(start)
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for neighbor in open_neighbors(arr, node):
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
    return regions


def normalize_size(size):
    """Validate a (rows, columns) size and make both dimensions odd.

    Returns:
        (rows, cols, error): error is None on success.
    """
    if size is None or isinstance(size, (str, bytes, dict)):
        return None, None, "size must be a (rows, columns) pair"
    try:
        items = list(size)
    except TypeError:
        return None, None, "size must be a (rows, columns) pair"
    if len(items) != 2:
        return None, None, f"size must contain exactly two values (rows, columns), got {len(items)}"
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            return None, None, f"maze size values must be integers, got {value!r}"
    rows, cols = int(items[0]), int(items[1])
    if rows <= 0 or cols <= 0:
        return None, None, f"maze size must be positive, got ({rows}, {cols})"
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        return None, None, f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}, got ({rows}, {cols})"
    if rows > MAX_MAZE_SIZE or cols > MAX_MAZE_SIZE:
        return None, None, f"maze size must not exceed {MAX_MAZE_SIZE}x{MAX_MAZE_SIZE}, got ({rows}, {cols})"
    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols, None


def _snap_axis(value, size):
    """Clamp a coordinate to the nearest odd cell index in [1, size-2]."""
    value = min(max(value, 1), size - 2)
    if value % 2 == 0:
        value = value + 1 if value + 1 <= size - 2 else value - 1
    return value


def snap_to_cell(point, rows, cols):
    """Map a matrix coordinate onto the nearest maze cell (odd row and column)."""
    return (_snap_axis(point[0], rows), _snap_axis(point[1], cols))
