"""Shared helpers for maze generation, solving and validation.

Coordinates are always [row, column] pairs. Internally they are represented
as tuples of Python ints.
"""

from collections import deque

import numpy as np

from config import MAX_MAZE_DIMENSION, PATH_VALUE, WALL_VALUE

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def require_int(value, name):
    """Return value as a Python int or raise TypeError (bools are rejected)."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def normalize_size(size):
    """Convert an int or (rows, cols) pair into a validated (rows, cols) tuple."""
    if isinstance(size, (tuple, list, np.ndarray)):
        if len(size) != 2:
            raise ValueError("size must contain exactly two values (rows, cols)")
        rows = require_int(size[0], "rows")
        cols = require_int(size[1], "cols")
    else:
        rows = cols = require_int(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    if rows > MAX_MAZE_DIMENSION or cols > MAX_MAZE_DIMENSION:
        raise ValueError(
            f"maze size ({rows}, {cols}) exceeds the maximum dimension {MAX_MAZE_DIMENSION}"
        )
    return rows, cols


def normalize_point(point, name="point"):
    """Convert a [row, column] pair into a tuple of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if not isinstance(point, (tuple, list, np.ndarray)):
        raise TypeError(f"{name} must be a [row, column] pair, got {type(point).__name__}")
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column]")
    row = require_int(point[0], f"{name} row")
    col = require_int(point[1], f"{name} column")
    return row, col


def to_coord_list(points):
    """Convert an iterable of coordinate tuples into a list of [row, col] lists."""
    return [[int(p[0]), int(p[1])] for p in points]


def validate_maze_matrix(maze_matrix):
    """Return maze_matrix as a 2-D integer numpy array containing only 0 and 1.

    Raises ValueError or TypeError with a descriptive message otherwise.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.array(maze_matrix)
        except Exception as exc:  # noqa: BLE001 - report any conversion failure
            raise TypeError(f"maze matrix cannot be converted to a numeric array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.dtype.kind not in "biu":
        raise TypeError(f"maze matrix must have an integer dtype, got {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if np.any((arr != PATH_VALUE) & (arr != WALL_VALUE)):
        raise ValueError("maze matrix must contain only the values 0 (path) and 1 (wall)")
    return arr


def check_point_in_bounds(shape, point, name):
    """Raise ValueError if point is outside a matrix of the given shape."""
    row, col = point
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}")


def prepare_search(maze_matrix, start_point, end_point):
    """Validate a maze and search endpoints; return (maze, start, end)."""
    maze = validate_maze_matrix(maze_matrix)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    check_point_in_bounds(maze.shape, start, "start_point")
    check_point_in_bounds(maze.shape, end, "end_point")
    if maze[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def open_neighbors(maze, node):
    """Yield 4-connected neighbours of node that are path cells (value 0)."""
    row, col = node
    rows, cols = maze.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            yield (n_row, n_col)


def bfs_distances(maze, start):
    """Breadth-first search over path cells.

    Returns (distance array with -1 for unreachable cells, visit order list).
    """
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    order = []
    queue = deque([start])
    while queue:
        current = queue.popleft()
        order.append(current)
        for neighbor in open_neighbors(maze, current):
            if dist[neighbor] < 0:
                dist[neighbor] = dist[current] + 1
                queue.append(neighbor)
    return dist, order


def snap_to_lattice(value, offset, limit):
    """Snap value down to the nearest index with the same parity as offset.

    The value must already lie inside [0, limit). The result is never below offset.
    """
    snapped = value - ((value - offset) % 2)
    if snapped < offset:
        snapped = offset
    return snapped
