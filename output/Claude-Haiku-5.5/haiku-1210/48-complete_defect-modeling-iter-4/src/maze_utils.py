"""Shared grid, coordinate and validation helpers for the maze system.

Conventions used across the whole project:
    * Maze matrices are 2-D numpy arrays with dtype uint8: 0 = open path, 1 = wall.
    * Coordinates are [row, column]. Internally (row, column) tuples are used,
      while every public result exposes lists [row, column].
"""

import math
from collections import deque

import numpy as np

OPEN = 0
WALL = 1
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_maze_matrix(maze_matrix):
    """Validate a maze matrix.

    Returns:
        (array, None) on success, where array is a uint8 numpy.ndarray,
        or (None, error_message) on failure.
    """
    if maze_matrix is None:
        return None, "Maze matrix is None."
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        return None, f"Maze matrix cannot be converted to an array: {exc}"
    if arr.size == 0:
        return None, "Maze matrix is empty."
    if arr.ndim != 2:
        return None, f"Maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)."
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        return None, f"Maze matrix must contain numeric values, got dtype {arr.dtype}."
    if not np.all(np.isin(arr, (0, 1))):
        return None, "Maze matrix values must be only 0 (open) or 1 (wall)."
    return arr.astype(np.uint8), None


def parse_point(point, shape=None, name="Point"):
    """Parse a [row, column] coordinate.

    Returns:
        ((row, column), None) on success or (None, error_message) on failure.
    """
    if point is None:
        return None, f"{name} must not be None; expected [row, column]."
    if isinstance(point, np.ndarray):
        seq = point.tolist()
    elif isinstance(point, (list, tuple)):
        seq = list(point)
    else:
        return None, (f"{name} must be a [row, column] list, tuple or array, "
                      f"got {type(point).__name__}.")
    if len(seq) != 2:
        return None, f"{name} must have exactly 2 coordinates [row, column], got {len(seq)}."
    for value in seq:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            return None, f"{name} coordinates must be integers, got {value!r}."
    row, col = int(seq[0]), int(seq[1])
    if shape is not None and not (0 <= row < shape[0] and 0 <= col < shape[1]):
        return None, (f"{name} [{row}, {col}] is out of bounds for maze of shape "
                      f"{shape[0]}x{shape[1]}.")
    return (row, col), None


def neighbors(node, rows, cols):
    """Yield the in-bounds orthogonal neighbours of a (row, col) node."""
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            yield (nr, nc)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs shared by all solvers.

    Returns:
        (array, start_tuple, end_tuple, None) or (None, None, None, error_message).
    """
    arr, error = validate_maze_matrix(maze_matrix)
    if error:
        return None, None, None, error
    start, error = parse_point(start_point, arr.shape, "Start point")
    if error:
        return None, None, None, error
    end, error = parse_point(end_point, arr.shape, "End point")
    if error:
        return None, None, None, error
    if arr[start] != OPEN:
        return None, None, None, f"Start point {list(start)} is a wall."
    if arr[end] != OPEN:
        return None, None, None, f"End point {list(end)} is a wall."
    return arr, start, end, None


def reconstruct_path(parent, end):
    """Rebuild a [row, col] list path from a parent map ending at ``end``."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return [[r, c] for r, c in path]


def search_result(algorithm, found, path, explored, elapsed, error=None):
    """Build the uniform result dictionary returned by every solver."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }


def bfs_distances(arr, start):
    """Return a dict mapping reachable open (row, col) nodes to BFS distance."""
    rows, cols = arr.shape
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(node, rows, cols):
            if arr[nb] == OPEN and nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def is_reachable(arr, start, end):
    """Return True if ``end`` can be reached from ``start`` over open cells."""
    return end in bfs_distances(arr, start)


def count_components(arr):
    """Count the number of 4-connected regions of open cells."""
    rows, cols = arr.shape
    open_mask = arr == OPEN
    seen = np.zeros(arr.shape, dtype=bool)
    count = 0
    for r, c in zip(*np.nonzero(open_mask)):
        if seen[r, c]:
            continue
        count += 1
        seen[r, c] = True
        stack = [(int(r), int(c))]
        while stack:
            node = stack.pop()
            for nb in neighbors(node, rows, cols):
                if open_mask[nb] and not seen[nb]:
                    seen[nb] = True
                    stack.append(nb)
    return count


def euclidean_or_manhattan(a, b, kind="manhattan"):
    """Distance between two (row, col) tuples."""
    dr = abs(a[0] - b[0])
    dc = abs(a[1] - b[1])
    if kind == "euclidean":
        return math.hypot(dr, dc)
    return float(dr + dc)
