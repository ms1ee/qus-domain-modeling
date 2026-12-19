"""Shared helper functions for generators, solvers, validators and analyzers.

Conventions:
    * Maze matrices are 2-D numpy arrays; 0 means open passage, 1 means wall.
    * Coordinates are [row, column] pairs.
    * Paths are lists of [row, column] lists including both endpoints.
    * ``path_length`` is the number of steps (edges), i.e. ``len(path) - 1``.
"""

from collections import deque

import numpy as np

UNIT_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_SIZE = 3


def validate_size(size):
    """Validate a maze size and return it as a Python int.

    Raises:
        TypeError: if size is not an integer.
        ValueError: if size is smaller than MIN_MAZE_SIZE (includes negatives).
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"maze size must be an integer, got {type(size).__name__}")
    size = int(size)
    if size < MIN_MAZE_SIZE:
        raise ValueError(f"maze size must be an integer >= {MIN_MAZE_SIZE}, got {size}")
    return size


def normalize_point(point, shape, name="point"):
    """Validate a [row, column] coordinate against a shape and return a tuple.

    Raises:
        TypeError: if the point is not a list/tuple/array of two integers.
        ValueError: if the point is missing, malformed or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(f"{name} must be a list or tuple [row, column], got {type(point).__name__}")
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(point)}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze of shape {rows}x{cols}")
    return row, col


def aligned_start(start_point, size):
    """Return the cell-aligned start point (cells live at even indices)."""
    row, col = normalize_point(start_point, (size, size), "start_point")
    return row - row % 2, col - col % 2


def end_cell(size):
    """Return the bottom-right cell coordinate used as the maze exit."""
    last = size - 1 if (size - 1) % 2 == 0 else size - 2
    return [last, last]


def validate_grid(maze_matrix):
    """Convert input to a validated uint8 maze matrix (copy).

    Raises:
        ValueError: for None, empty, non-2D matrices or values other than 0/1.
        TypeError: for non-convertible or non-numeric matrices.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - report any conversion failure
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    if not np.all(np.isin(arr, [0, 1])):
        raise ValueError("maze matrix values must be 0 (open) or 1 (wall)")
    return arr.astype(np.uint8)


def open_neighbors(open_mask, node):
    """Yield the 4-directional open neighbours of a node."""
    row, col = node
    rows, cols = open_mask.shape
    for d_row, d_col in UNIT_DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_mask[n_row, n_col]:
            yield (n_row, n_col)


def count_open_components(open_mask):
    """Count connected components formed by open cells."""
    rows, cols = open_mask.shape
    seen = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    for row in range(rows):
        for col in range(cols):
            if open_mask[row, col] and not seen[row, col]:
                components += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for neighbour in open_neighbors(open_mask, node):
                        if not seen[neighbour]:
                            seen[neighbour] = True
                            queue.append(neighbour)
    return components


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs for a search and return (open_mask, start, end).

    Raises:
        ValueError / TypeError with a descriptive message for invalid inputs.
    """
    grid = validate_grid(maze_matrix)
    shape = grid.shape
    start = normalize_point(start_point, shape, "start_point")
    end = normalize_point(end_point, shape, "end_point")
    open_mask = grid == 0
    if not open_mask[start]:
        raise ValueError(f"start point {list(start)} lies on a wall")
    if not open_mask[end]:
        raise ValueError(f"end point {list(end)} lies on a wall")
    return open_mask, start, end


def reconstruct_path(parents, end):
    """Rebuild a [row, column] path from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path


def make_result(found, path, explored, elapsed):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": max(len(path) - 1, 0),
        "search_time": float(elapsed),
    }
