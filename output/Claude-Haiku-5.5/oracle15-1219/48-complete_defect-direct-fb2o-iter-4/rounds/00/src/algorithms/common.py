"""Shared helpers for maze generators, solvers, validators and utilities.

Conventions used throughout the project:
    * A maze is a 2-D numpy.ndarray with dtype uint8; 0 = open cell, 1 = wall.
    * Coordinates are always [row, column] pairs of Python ints.
    * Generated mazes place passable cells at odd (row, column) indices;
      even indices are walls that separate cells or form the border.
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_int_value(value):
    """Return True if value is an integer (bool excluded)."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_point(point, name="point"):
    """Convert a [row, col] list/tuple/ndarray into a tuple of Python ints.

    Raises:
        TypeError: if the point is not a pair of integers.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}")
    if not all(is_int_value(v) for v in point):
        raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    return (int(point[0]), int(point[1]))


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if point lies outside a maze of the given shape."""
    row, col = point
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a maze of shape {tuple(shape)}"
        )


def parse_size(size):
    """Parse a maze size given as an int or a (rows, cols) pair.

    Raises:
        TypeError: for non-integer sizes.
        ValueError: for negative/zero sizes or sizes smaller than 3.
    """
    if is_int_value(size):
        dims = [size, size]
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        dims = list(size)
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if not all(is_int_value(d) for d in dims):
        raise TypeError(f"size values must be integers, got {size!r}")
    rows, cols = int(dims[0]), int(dims[1])
    if rows <= 0 or cols <= 0:
        raise ValueError(f"size must be positive, got {(rows, cols)}")
    if rows < 3 or cols < 3:
        raise ValueError(
            f"size must be at least 3 in each dimension to form a maze, got {(rows, cols)}"
        )
    return rows, cols


def cell_grid_shape(shape):
    """Return the number of passable cells per dimension for a maze shape."""
    return (shape[0] - 1) // 2, (shape[1] - 1) // 2


def is_cell(point, shape):
    """Return True if point is a passable cell position of a generated maze."""
    nr, nc = cell_grid_shape(shape)
    r, c = point
    return (
        r % 2 == 1
        and c % 2 == 1
        and 1 <= r <= 2 * nr - 1
        and 1 <= c <= 2 * nc - 1
    )


def _snap_axis(value, cells):
    max_cell = 2 * cells - 1
    if value > max_cell:
        return max_cell
    if value % 2 == 0:
        return value + 1 if value + 1 <= max_cell else value - 1
    return value


def snap_to_cell(point, shape):
    """Move an in-bounds point onto the nearest passable cell position."""
    nr, nc = cell_grid_shape(shape)
    return (_snap_axis(point[0], nr), _snap_axis(point[1], nc))


def end_cell(shape):
    """Return the bottom-right passable cell, used as the maze exit."""
    nr, nc = cell_grid_shape(shape)
    return (2 * nr - 1, 2 * nc - 1)


def coerce_maze(maze_matrix):
    """Check a maze matrix and convert it to a numpy array.

    Returns:
        (array, errors): array is None when errors is non-empty.
    """
    if maze_matrix is None:
        return None, ["maze_matrix is None"]
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # ragged lists, unsupported objects, ...
            return None, [f"maze_matrix cannot be converted to a numpy array: {exc}"]
    if arr.size == 0:
        return None, ["maze_matrix is empty"]
    if arr.ndim != 2:
        return None, [f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]
    if arr.dtype.kind not in "biuf":
        return None, [f"maze_matrix must contain numeric values, got dtype {arr.dtype}"]
    invalid = arr[(arr != 0) & (arr != 1)]
    if invalid.size:
        samples = np.unique(invalid)[:5].tolist()
        return None, [
            f"maze_matrix values must be 0 (open) or 1 (wall); invalid values found: {samples}"
        ]
    return arr, []


def prepare_inputs(maze_matrix, start_point, end_point):
    """Validate solver inputs.

    Returns:
        (open_grid, start, end) where open_grid is a boolean array (True = open).

    Raises:
        TypeError / ValueError with a descriptive message on invalid input.
    """
    arr, errors = coerce_maze(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    check_in_bounds(start, arr.shape, "start_point")
    check_in_bounds(end, arr.shape, "end_point")
    grid = arr == 0
    if not grid[start]:
        raise ValueError(f"start_point {list(start)} is a wall cell")
    if not grid[end]:
        raise ValueError(f"end_point {list(end)} is a wall cell")
    return grid, start, end


def open_neighbors(grid, cell):
    """Yield the orthogonal open neighbours of cell in a boolean open-grid."""
    rows, cols = grid.shape
    r, c = cell
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc]:
            yield (nr, nc)


def reachable_cells(grid, start):
    """Return the set of open cells reachable from start (flood fill)."""
    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nb in open_neighbors(grid, current):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def reconstruct_path(parent, end):
    """Rebuild a [row, col] list path from a parent map ending at end."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def make_result(algorithm, found, path, explored, elapsed, error=None):
    """Build the standard solver result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path if found else [],
        "explored_nodes_count": int(explored),
        "path_length": len(path) if found else 0,
        "search_time": float(elapsed),
        "error": error,
    }
