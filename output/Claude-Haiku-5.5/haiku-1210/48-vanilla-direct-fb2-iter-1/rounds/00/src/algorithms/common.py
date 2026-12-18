"""Shared grid helpers for generators, solvers, validators and analyzers.

Coordinates are always [row, column]. Internally they are represented as
tuples of Python ints; public results convert them to lists of [row, column].
"""
from collections import deque

import numpy as np

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_size(size):
    """Convert size (int or (rows, cols)) to odd (rows, cols) with minimum 3.

    Even dimensions are increased by one so that the maze has a wall border and
    a regular grid of passage cells.
    """
    if isinstance(size, bool):
        raise ValueError("maze size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        values = list(size)
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError("maze size must contain only integers")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise ValueError("maze size must be an integer or a (rows, cols) pair")
    if rows < 3 or cols < 3:
        raise ValueError(
            f"maze size must be at least 3 in each dimension, got ({rows}, {cols})"
        )
    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


def normalize_point(point, name="point"):
    """Convert a coordinate pair into a tuple (row, column) of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"{name} must be a coordinate pair [row, column]") from exc
    if arr.shape != (2,):
        raise ValueError(
            f"{name} must be a coordinate pair [row, column], got {point!r}"
        )
    if not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    return int(arr[0]), int(arr[1])


def _snap_axis(value, length):
    """Snap a generator start coordinate to an odd (passage) index."""
    if value % 2 == 1:
        return value
    return value + 1 if value + 1 < length else value - 1


def snap_to_cell(point, rows, cols):
    """Validate a start point for a generator and snap it to a passage cell.

    Raises ValueError if the point is out of bounds.
    """
    row, col = normalize_point(point, "start_point")
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"start point {[row, col]} is out of bounds for maze shape {(rows, cols)}"
        )
    return _snap_axis(row, rows), _snap_axis(col, cols)


def open_neighbors(maze, row, col):
    """Return the list of 4-connected open (value 0) neighbours of a cell."""
    rows, cols = maze.shape
    result = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            result.append((n_row, n_col))
    return result


def count_open_neighbors(maze, row, col):
    """Count open orthogonal neighbours of a cell."""
    return len(open_neighbors(maze, row, col))


def bfs_distances(maze, start):
    """Return a dict mapping every open cell reachable from start to its distance."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in open_neighbors(maze, node[0], node[1]):
            if neighbor not in dist:
                dist[neighbor] = dist[node] + 1
                queue.append(neighbor)
    return dist


def farthest_cell(maze, start):
    """Return the reachable open cell with the greatest BFS distance from start."""
    dist = bfs_distances(maze, start)
    return max(dist, key=lambda cell: dist[cell])


def count_open_components(maze):
    """Count 4-connected regions formed by open cells (value 0)."""
    open_mask = maze == 0
    seen = np.zeros(maze.shape, dtype=bool)
    count = 0
    for row, col in np.argwhere(open_mask):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        count += 1
        seen[row, col] = True
        stack = [(row, col)]
        while stack:
            c_row, c_col = stack.pop()
            for neighbor in open_neighbors(maze, c_row, c_col):
                if not seen[neighbor]:
                    seen[neighbor] = True
                    stack.append(neighbor)
    return count


def check_maze_matrix(maze_matrix):
    """Raise ValueError/TypeError with a descriptive message for invalid matrices."""
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze matrix must be 2-dimensional, got shape {maze_matrix.shape}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze matrix is empty")
    if not (np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == bool):
        raise TypeError(
            f"maze matrix has incorrect data type {maze_matrix.dtype}; expected integer values"
        )
    if not np.isin(maze_matrix, (0, 1)).all():
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall)")


def prepare_solver_inputs(maze_matrix, start_point, end_point):
    """Validate solver inputs and return (maze, start_tuple, end_tuple)."""
    check_maze_matrix(maze_matrix)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    rows, cols = maze_matrix.shape
    for name, point in (("start_point", start), ("end_point", end)):
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze shape {(rows, cols)}"
            )
        if int(maze_matrix[point[0], point[1]]) != 0:
            raise ValueError(f"{name} {list(point)} is a wall, not a path cell")
    return maze_matrix, start, end


def reconstruct_path(parent, end):
    """Rebuild a path from start to end using a parent map (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_result(algorithm, found, nodes, explored, elapsed, error=None):
    """Build the standard solver result dictionary."""
    path = [[int(row), int(col)] for row, col in nodes] if found else []
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": max(len(path) - 1, 0),
        "search_time": float(elapsed),
        "error": error,
    }


def build_error_result(algorithm, message):
    """Build a solver result describing an input or runtime error."""
    return build_result(algorithm, False, [], 0, 0.0, error=message)
