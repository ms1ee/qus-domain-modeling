"""Shared helpers for maze validation, generation and search.

Conventions:
    * Maze matrices are 2-D integer arrays: 0 is a passable path, 1 is a wall.
    * Coordinates are [row, column] pairs.
"""

import numbers
from collections import deque

import numpy as np

from config import PATH_VALUE, WALL_VALUE

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def check_maze(maze_matrix):
    """Validate a maze matrix.

    Returns:
        (array, errors): ``array`` is the validated numpy array when there are
        no errors, otherwise None. ``errors`` is a list of error strings.
    """
    if maze_matrix is None:
        return None, ["maze matrix is None"]
    if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
        return None, [
            "maze matrix must be a numpy.ndarray or list, "
            f"got {type(maze_matrix).__name__}"
        ]
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        return None, [f"maze matrix cannot be converted to a numeric array: {exc}"]
    if arr.size == 0:
        return None, ["maze matrix is empty"]
    if arr.dtype.kind not in "biu":
        return None, [
            f"incorrect data type {arr.dtype}; maze values must be integers 0 or 1"
        ]
    if arr.ndim != 2:
        return None, [f"incorrect shape {arr.shape}; maze matrix must be 2-dimensional"]
    invalid = np.unique(arr[(arr != PATH_VALUE) & (arr != WALL_VALUE)])
    if invalid.size > 0:
        values = ", ".join(str(v) for v in invalid[:5].tolist())
        return None, [f"maze contains values other than 0 and 1: {values}"]
    return arr, []


def normalize_point(point, shape, name="point"):
    """Convert a coordinate into a tuple of python ints within ``shape``.

    Returns:
        (point_tuple, error): error is None on success.
    """
    if point is None:
        return None, f"{name} is missing"
    try:
        seq = list(point)
    except TypeError:
        return None, f"{name} must be a coordinate pair [row, column]"
    if len(seq) != 2:
        return None, f"{name} must contain exactly two values [row, column], got {len(seq)}"
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Integral):
            return None, f"{name} coordinates must be integers, got {value!r}"
    row, col = int(seq[0]), int(seq[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        return None, (
            f"{name} [{row}, {col}] is out of bounds for maze of shape {tuple(shape)}"
        )
    return (row, col), None


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns:
        (grid, start, end, error)
    """
    grid, errors = check_maze(maze_matrix)
    if errors:
        return None, None, None, errors[0]
    start, error = normalize_point(start_point, grid.shape, "start_point")
    if error:
        return None, None, None, error
    end, error = normalize_point(end_point, grid.shape, "end_point")
    if error:
        return None, None, None, error
    if grid[start] != PATH_VALUE:
        return None, None, None, f"start point {list(start)} is a wall"
    if grid[end] != PATH_VALUE:
        return None, None, None, f"end point {list(end)} is a wall"
    return grid, start, end, None


def path_to_list(nodes):
    """Convert a sequence of (row, col) tuples into a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in nodes]


def make_result(found, path_nodes, explored, path_length, search_time, error=None):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path_to_list(path_nodes),
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(search_time),
        "error": error,
    }


def reconstruct_path(parent, start, end):
    """Walk parent links from end back to start and return start->end order."""
    nodes = []
    node = end
    while node is not None:
        nodes.append(node)
        node = parent[node]
    nodes.reverse()
    return nodes


def iter_neighbors(grid, node):
    """Yield passable 4-connected neighbours of ``node``."""
    row, col = node
    rows, cols = grid.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == PATH_VALUE:
            yield (n_row, n_col)


def count_open_neighbors(grid, row, col):
    """Count passable 4-connected neighbours of a cell."""
    return sum(1 for _ in iter_neighbors(grid, (row, col)))


def count_components(grid):
    """Count connected components of passable cells."""
    rows, cols = grid.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r, c] == PATH_VALUE and not seen[r, c]:
                count += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in iter_neighbors(grid, node):
                        if not seen[nb]:
                            seen[nb] = True
                            queue.append(nb)
    return count
