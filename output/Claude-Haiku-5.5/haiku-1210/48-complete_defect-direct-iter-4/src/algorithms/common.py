"""Shared validation, graph traversal and result helpers for maze algorithms."""

from collections import deque

import numpy as np

from config import DIRECTIONS, OPEN, WALL


def _is_int(value):
    """Return True for real integers (excluding booleans)."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_size(size):
    """Convert a maze size into a (rows, cols) tuple of positive ints.

    Accepts a single integer (square maze) or a (rows, cols) pair.
    Raises TypeError for wrong types and ValueError for non-positive sizes.
    """
    if _is_int(size):
        rows = cols = int(size)
    else:
        try:
            rows_raw, cols_raw = size
        except (TypeError, ValueError):
            raise TypeError("maze size must be an integer or a (rows, cols) pair of integers")
        if not (_is_int(rows_raw) and _is_int(cols_raw)):
            raise TypeError(f"maze size must contain integers, got {size!r}")
        rows, cols = int(rows_raw), int(cols_raw)
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive in both dimensions, got {rows}x{cols}")
    return rows, cols


def normalize_point(point, shape, name="point"):
    """Convert a [row, column] coordinate into a tuple of ints inside ``shape``."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        row, col = point
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    if not (_is_int(row) and _is_int(col)):
        raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    row, col = int(row), int(col)
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(f"{name} [{row}, {col}] is out of bounds for maze shape {tuple(shape)}")
    return row, col


def coerce_maze(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array of 0/1 values.

    Raises ValueError/TypeError with a descriptive message when the matrix is
    missing, empty, not two-dimensional, non-numeric or contains values other
    than 0 and 1.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except (TypeError, ValueError) as exc:
            raise TypeError(f"maze matrix could not be converted to a numpy array: {exc}")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    invalid = ~np.isin(arr, (0, 1))
    if invalid.any():
        sample = np.unique(arr[invalid])[:5].tolist()
        raise ValueError(
            f"maze matrix may only contain 0 (open) and 1 (wall); invalid values found: {sample}"
        )
    return arr.astype(np.uint8)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze, start and end for a search. Returns (grid, start, end)."""
    grid = coerce_maze(maze_matrix)
    start = normalize_point(start_point, grid.shape, "start_point")
    end = normalize_point(end_point, grid.shape, "end_point")
    if grid[start] == WALL:
        raise ValueError(f"start_point {list(start)} is a wall")
    if grid[end] == WALL:
        raise ValueError(f"end_point {list(end)} is a wall")
    return grid, start, end


def open_neighbors(grid, node):
    """Return the orthogonal open neighbours of ``node`` as (row, col) tuples."""
    row, col = node
    rows, cols = grid.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == OPEN:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, end):
    """Rebuild the start->end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_result(found=False, path=None, explored=0, search_time=0.0, error=None):
    """Create the standard pathfinding result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path] if path else []
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(search_time),
        "error": error,
    }


def flood_fill(grid, start, seen=None):
    """Mark every open cell reachable from ``start`` in ``seen`` and return it."""
    if seen is None:
        seen = np.zeros(grid.shape, dtype=bool)
    seen[start] = True
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(grid, node):
            if not seen[neighbour]:
                seen[neighbour] = True
                queue.append(neighbour)
    return seen


def count_open_regions(grid):
    """Count the number of connected regions formed by open cells."""
    seen = np.zeros(grid.shape, dtype=bool)
    regions = 0
    rows, cols = grid.shape
    for row in range(rows):
        for col in range(cols):
            if grid[row, col] == OPEN and not seen[row, col]:
                regions += 1
                flood_fill(grid, (row, col), seen)
    return regions


def prepare_generation(size, start_point=None):
    """Validate generation arguments.

    Maze cells live on even row/column indices; odd indices hold walls or
    passages between cells. A requested start point is snapped down to the
    nearest cell (even coordinates). Returns (rows, cols, start, end) where
    ``end`` is the bottom-right cell.
    """
    rows, cols = normalize_size(size)
    if start_point is None:
        row, col = 0, 0
    else:
        row, col = normalize_point(start_point, (rows, cols), "start_point")
    start = (row - row % 2, col - col % 2)
    end = ((rows - 1) // 2 * 2, (cols - 1) // 2 * 2)
    return rows, cols, start, end


def build_generation_result(maze, start, end, elapsed):
    """Create the successful generation result dictionary."""
    return {
        "maze_matrix": maze,
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": float(elapsed),
        "error": None,
    }


def generation_failure(error, elapsed=0.0):
    """Create the failed generation result dictionary."""
    return {
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": float(elapsed),
        "error": error,
    }
