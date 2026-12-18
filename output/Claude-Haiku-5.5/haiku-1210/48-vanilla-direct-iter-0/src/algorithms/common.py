"""Shared helpers for maze generation, solving and validation."""

from collections import deque

import numpy as np

from config import ALGORITHM_ALIASES, DIRECTIONS, MAX_MAZE_SIZE, MIN_MAZE_SIZE


def normalize_algorithm(name, allowed):
    """Return the canonical lower-case algorithm name or raise ValueError."""
    if not isinstance(name, str):
        raise TypeError(f"algorithm name must be a string, got {type(name).__name__}")
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    if key not in allowed:
        raise ValueError(f"unsupported algorithm '{name}'; expected one of {list(allowed)}")
    return key


def is_int_value(value):
    """Return True for Python or numpy integers that are not booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_size(size):
    """Normalise a maze size to an odd (rows, cols) pair.

    ``size`` may be an integer or a [rows, cols] pair. Even dimensions are
    rounded up to the next odd number so that the cell grid is well defined.
    """
    if is_int_value(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2 and all(
        is_int_value(v) for v in size
    ):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a [rows, cols] pair of integers")

    for dim in (rows, cols):
        if dim < 0:
            raise ValueError(f"maze size must be positive, got {dim}")
        if dim < MIN_MAZE_SIZE:
            raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {dim}")
        if dim > MAX_MAZE_SIZE:
            raise ValueError(f"maze size must not exceed {MAX_MAZE_SIZE}, got {dim}")

    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


def normalize_point(point, shape, name="point"):
    """Validate a [row, column] coordinate against a matrix shape.

    Returns a tuple of Python ints. Raises TypeError for malformed input and
    ValueError for out-of-bounds coordinates.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if not isinstance(point, (list, tuple, np.ndarray)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair")
    for value in point:
        if not is_int_value(value):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(point[0]), int(point[1])
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return (row, col)


def validate_grid(maze_matrix):
    """Validate a maze matrix and return it as a numpy array.

    The matrix must be a non-empty 2-D numeric array containing only 0 and 1.
    Raises TypeError for non-numeric or non-array input and ValueError for
    empty, wrongly shaped or out-of-range content.
    """
    if isinstance(maze_matrix, (list, tuple)):
        try:
            maze_matrix = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze_matrix could not be converted to an array: {exc}") from exc
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        )
    if maze_matrix.dtype.kind not in "biu":
        raise TypeError(f"maze_matrix must contain numeric 0/1 values, got dtype {maze_matrix.dtype}")
    if not np.isin(maze_matrix, (0, 1)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return maze_matrix


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search. Returns (grid, start, end)."""
    grid = validate_grid(maze_matrix)
    start = normalize_point(start_point, grid.shape, "start_point")
    end = normalize_point(end_point, grid.shape, "end_point")
    if grid[start] == 1:
        raise ValueError(f"start_point {list(start)} is located on a wall")
    if grid[end] == 1:
        raise ValueError(f"end_point {list(end)} is located on a wall")
    return grid, start, end


def neighbors(rows, cols, row, col):
    """Yield in-bounds four-neighbours of (row, col)."""
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield (n_row, n_col)


def make_result(found, path, explored, search_time, error=None):
    """Build the standard search result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(search_time),
        "error": error,
    }


def failure_result(message):
    """Return a search result describing a failure."""
    return make_result(False, [], 0, 0.0, message)


def reconstruct_path(parent, end):
    """Rebuild a start-to-end path from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def open_cell_list(grid):
    """Return a nested list of booleans, True where the cell is a path."""
    return (np.asarray(grid) == 0).tolist()


def flood_fill(open_cells, start):
    """Return the set of open cells reachable from start."""
    rows = len(open_cells)
    cols = len(open_cells[0]) if rows else 0
    seen = {start}
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for n_row, n_col in neighbors(rows, cols, row, col):
            if open_cells[n_row][n_col] and (n_row, n_col) not in seen:
                seen.add((n_row, n_col))
                queue.append((n_row, n_col))
    return seen


def count_path_components(grid):
    """Count connected regions formed by path cells (value 0)."""
    open_cells = open_cell_list(grid)
    rows = len(open_cells)
    cols = len(open_cells[0]) if rows else 0
    remaining = {(r, c) for r in range(rows) for c in range(cols) if open_cells[r][c]}
    count = 0
    while remaining:
        start = next(iter(remaining))
        component = flood_fill(open_cells, start)
        remaining -= component
        count += 1
    return count


def is_reachable(grid, start, end):
    """Return True if end can be reached from start through path cells."""
    open_cells = open_cell_list(grid)
    return end in flood_fill(open_cells, start)
