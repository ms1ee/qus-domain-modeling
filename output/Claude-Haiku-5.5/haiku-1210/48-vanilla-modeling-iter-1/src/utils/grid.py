"""Shared grid helpers for maze matrices.

All coordinates use the [row, column] convention.
Open cells (paths) have value 0; walls have value 1.
"""

import numbers
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_size(size):
    """Convert an int or (rows, cols) pair into a positive (rows, cols) tuple."""
    if isinstance(size, bool):
        raise ValueError("maze size must be an int or a (rows, cols) pair of ints")
    if isinstance(size, numbers.Integral):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        rows, cols = size[0], size[1]
        for value in (rows, cols):
            if isinstance(value, bool) or not isinstance(value, numbers.Integral):
                raise ValueError("maze size must contain integers only")
        rows, cols = int(rows), int(cols)
    else:
        raise ValueError("maze size must be an int or a (rows, cols) pair of ints")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    return rows, cols


def to_point(point, shape, name="point"):
    """Validate a [row, column] coordinate against a shape and return a tuple."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, column], got {point!r}")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    row, col = int(row), int(col)
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {(rows, cols)}"
        )
    return row, col


def check_maze_array(maze_matrix):
    """Raise ValueError with a clear message if the matrix is unusable for search."""
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze matrix must be 2-dimensional, got shape {maze_matrix.shape}"
        )
    if maze_matrix.dtype.kind not in "biuf":
        raise ValueError(
            f"maze matrix must contain numeric values, got dtype {maze_matrix.dtype}"
        )


def check_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search. Returns (start, end) tuples."""
    check_maze_array(maze_matrix)
    shape = maze_matrix.shape
    start = to_point(start_point, shape, "start_point")
    end = to_point(end_point, shape, "end_point")
    if maze_matrix[start] != 0:
        raise ValueError(f"start point {list(start)} is a wall")
    if maze_matrix[end] != 0:
        raise ValueError(f"end point {list(end)} is a wall")
    return start, end


def open_list(maze_matrix):
    """Return a nested Python list of booleans where True marks an open cell."""
    return (np.asarray(maze_matrix) == 0).tolist()


def neighbors(open_grid, row, col):
    """Return open 4-connected neighbours of (row, col)."""
    rows = len(open_grid)
    cols = len(open_grid[0]) if rows else 0
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_grid[n_row][n_col]:
            result.append((n_row, n_col))
    return result


def bfs_distances(open_grid, start):
    """Breadth-first distances from start over open cells."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(open_grid, node[0], node[1]):
            if nb not in distances:
                distances[nb] = distances[node] + 1
                queue.append(nb)
    return distances


def count_components(open_grid):
    """Count connected regions formed by open cells."""
    rows = len(open_grid)
    cols = len(open_grid[0]) if rows else 0
    seen = set()
    count = 0
    for row in range(rows):
        for col in range(cols):
            if open_grid[row][col] and (row, col) not in seen:
                count += 1
                seen.update(bfs_distances(open_grid, (row, col)).keys())
    return count


def reconstruct_path(parent, end):
    """Rebuild a [row, column] list path from a parent map ending at end."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return [[int(r), int(c)] for r, c in path]
