"""Shared helpers used by the maze generators, solvers, validator and utilities."""

import numbers
from collections import deque

import numpy as np

from config import (
    DEFAULT_START_POINT,
    DIRECTIONS,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
    PATH,
)


def check_maze_matrix(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Args:
        maze_matrix: numpy.ndarray or nested list. 0 = path, 1 = wall.

    Returns:
        numpy.ndarray with dtype uint8 and only values 0 and 1.

    Raises:
        ValueError: With a descriptive message if the matrix is invalid.
    """
    if maze_matrix is None:
        raise ValueError("Maze matrix must not be None")
    if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
        raise ValueError(
            "Maze matrix must be a numpy.ndarray or nested list, "
            f"got {type(maze_matrix).__name__}"
        )
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Maze matrix could not be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("Maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"Maze matrix must be two-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"Maze matrix must contain numeric values only, got dtype {arr.dtype}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("Maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def to_point(point, shape, name="point"):
    """Convert a [row, column] coordinate into a validated tuple of ints.

    Args:
        point: Sequence of length 2 containing integers.
        shape: (rows, cols) of the maze used for bounds checking.
        name: Name used in error messages.

    Returns:
        tuple (row, col) of Python ints.

    Raises:
        ValueError: If the point is malformed or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if not isinstance(point, (list, tuple, np.ndarray)):
        raise ValueError(f"{name} must be a sequence [row, column], got {type(point).__name__}")
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, column]")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for a maze of shape ({rows}, {cols})"
        )
    return (row, col)


def to_open_point(maze, point, name="point"):
    """Validate a coordinate that must lie on an open path cell."""
    row, col = to_point(point, maze.shape, name)
    if maze[row, col] != PATH:
        raise ValueError(f"{name} {[row, col]} is a wall; it must be an open path cell")
    return (row, col)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze, start and end for a search.

    Returns:
        (maze, start, end) where start and end are (row, col) tuples.

    Raises:
        ValueError: With a descriptive message on any invalid input.
    """
    maze = check_maze_matrix(maze_matrix)
    start = to_open_point(maze, start_point, "start_point")
    end = to_open_point(maze, end_point, "end_point")
    return maze, start, end


def open_neighbors(maze, node):
    """Return the open orthogonal neighbours of a (row, col) node."""
    row, col = node
    rows, cols = maze.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH:
            result.append((n_row, n_col))
    return result


def manhattan_distance(a, b):
    """Manhattan distance between two (row, col) coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def reconstruct_path(parents, end):
    """Rebuild a [row, col] path list from a parent mapping.

    Args:
        parents: dict mapping node -> parent node (None for the start).
        end: The final node of the path.

    Returns:
        list of [row, col] lists ordered from start to end.
    """
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def build_solver_result(found, path, explored, search_time, error=None):
    """Build the standard result dictionary returned by every solver."""
    return {
        "success": error is None,
        "found_solution": bool(found) and error is None,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": error,
    }


def bfs_distances(maze, start):
    """Compute shortest step distances from start to every reachable open cell.

    Returns:
        numpy.ndarray of int64 with -1 for unreachable or wall cells.
    """
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(maze, node):
            if dist[neighbour] < 0:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return dist


def open_cells_connected(maze):
    """Return True if all open cells form a single connected region."""
    open_mask = maze == PATH
    if not open_mask.any():
        return False
    first = tuple(int(v) for v in np.argwhere(open_mask)[0])
    dist = bfs_distances(maze, first)
    return bool(np.all(dist[open_mask] >= 0))


def normalize_size(size):
    """Validate a maze size and return odd (rows, cols) dimensions.

    Args:
        size: int or (rows, cols) pair of positive integers.

    Returns:
        (rows, cols) tuple of odd integers.

    Raises:
        ValueError: If the size is negative, zero, too small, too large or malformed.
    """
    if isinstance(size, bool):
        raise ValueError("size must be an integer or a (rows, cols) pair, not bool")
    if isinstance(size, numbers.Integral):
        dims = [int(size), int(size)]
    elif (
        isinstance(size, (list, tuple, np.ndarray))
        and len(size) == 2
        and all(isinstance(v, numbers.Integral) and not isinstance(v, bool) for v in size)
    ):
        dims = [int(v) for v in size]
    else:
        raise ValueError("size must be an integer or a (rows, cols) pair of integers")
    normalized = []
    for dim in dims:
        if dim <= 0:
            raise ValueError(f"maze size must be positive, got {dim}")
        if dim < MIN_MAZE_SIZE:
            raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {dim}")
        if dim > MAX_MAZE_SIZE:
            raise ValueError(f"maze size must be at most {MAX_MAZE_SIZE}, got {dim}")
        if dim % 2 == 0:
            dim += 1
        normalized.append(dim)
    return normalized[0], normalized[1]


def _snap_coordinate(value, limit):
    """Snap a coordinate to the nearest cell coordinate (odd index) inside the grid."""
    if value % 2 == 1:
        return value
    if value + 1 <= limit - 2:
        return value + 1
    return value - 1


def prepare_generation(size, start_point=None):
    """Validate generation arguments.

    Returns:
        (rows, cols, start) where start is a snapped (row, col) cell coordinate.

    Raises:
        ValueError: On invalid size or out-of-bounds start coordinates.
    """
    rows, cols = normalize_size(size)
    if start_point is None:
        start_point = DEFAULT_START_POINT
    row, col = to_point(start_point, (rows, cols), "start_point")
    return rows, cols, (_snap_coordinate(row, rows), _snap_coordinate(col, cols))


def farthest_point(maze, start):
    """Return the open cell farthest (in steps) from start."""
    dist = bfs_distances(maze, start)
    index = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return (int(index[0]), int(index[1]))


def build_generation_result(algorithm, maze, start, generation_time):
    """Build the standard successful generation result."""
    end = farthest_point(maze, start)
    open_cells = int(np.count_nonzero(maze == PATH))
    return {
        "success": True,
        "algorithm": algorithm,
        "maze_matrix": maze,
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": float(generation_time),
        "statistics": {
            "rows": int(maze.shape[0]),
            "cols": int(maze.shape[1]),
            "open_cells": open_cells,
            "wall_cells": int(maze.size - open_cells),
        },
        "error": None,
    }


def build_generation_failure(algorithm, message):
    """Build the standard failed generation result."""
    return {
        "success": False,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
        "statistics": {},
        "error": message,
    }
