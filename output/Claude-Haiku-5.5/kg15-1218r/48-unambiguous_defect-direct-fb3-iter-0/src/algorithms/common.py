"""Shared helpers for maze generators, solvers, validators and analyzers.

Maze matrix format
------------------
A maze is a 2-D numpy array of dtype uint8 with values 0 (path) and 1 (wall).
A maze with `n` cells per side has shape (2n-1, 2n-1). Cells sit at
even-even positions, walls between neighbouring cells sit at mixed-parity
positions, and odd-odd positions are always walls (pillars).

Coordinates are always [row, column].
"""

import warnings
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
PATH = 0
WALL = 1


def _is_ragged(value):
    """Return True if a nested list/tuple has inconsistent row lengths."""
    if not isinstance(value, (list, tuple)) or not value:
        return False
    if all(isinstance(row, (list, tuple)) for row in value):
        lengths = {len(row) for row in value}
        if len(lengths) > 1:
            return True
        return any(_is_ragged(row) for row in value)
    return False


def check_maze(maze_matrix):
    """Check the format of a maze matrix.

    Returns:
        (ok, message, grid) where grid is a uint8 ndarray of 0/1 values when ok,
        otherwise None.
    """
    if maze_matrix is None:
        return False, "maze_matrix is None", None
    if isinstance(maze_matrix, (str, bytes, dict, set)):
        return False, "maze_matrix must be a numeric matrix, got " + type(maze_matrix).__name__, None
    if _is_ragged(maze_matrix):
        return False, "maze_matrix rows have inconsistent lengths (ragged matrix)", None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arr = np.asarray(maze_matrix)
    except Exception as exc:  # unconvertible input
        return False, f"maze_matrix cannot be converted to a numeric array: {exc}", None
    if arr.size == 0:
        return False, "maze_matrix is empty", None
    if arr.dtype.kind not in "biuf":
        return False, f"maze_matrix must contain numeric values only, got dtype {arr.dtype}", None
    if arr.ndim != 2:
        return False, f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)", None
    if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
        return False, "maze_matrix contains non-finite values (NaN or inf)", None
    if not np.all((arr == PATH) | (arr == WALL)):
        return False, "maze_matrix values must be only 0 (path) or 1 (wall)", None
    return True, "", arr.astype(np.uint8)


def parse_point(point, shape=None, name="point"):
    """Parse a [row, column] coordinate.

    Returns:
        (ok, message, (row, col)) with Python ints, or (False, msg, None).
    """
    if point is None:
        return False, f"{name} is required", None
    values = None
    if isinstance(point, np.ndarray):
        if point.ndim == 1:
            values = point.tolist()
    elif isinstance(point, (list, tuple)):
        values = list(point)
    if values is None or len(values) != 2:
        return False, f"{name} must be a sequence of two integers [row, column]", None
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            return False, f"{name} coordinates must be integers, got {value!r}", None
    row, col = int(values[0]), int(values[1])
    if shape is not None and not (0 <= row < shape[0] and 0 <= col < shape[1]):
        return False, f"{name} [{row}, {col}] is out of bounds for maze shape {tuple(shape)}", None
    return True, "", (row, col)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs for a pathfinding call.

    Returns:
        (ok, message, grid, start, end)
    """
    ok, msg, grid = check_maze(maze_matrix)
    if not ok:
        return False, msg, None, None, None
    ok, msg, start = parse_point(start_point, grid.shape, "start_point")
    if not ok:
        return False, msg, None, None, None
    ok, msg, end = parse_point(end_point, grid.shape, "end_point")
    if not ok:
        return False, msg, None, None, None
    if grid[start[0], start[1]] == WALL:
        return False, f"start_point {list(start)} is a wall", None, None, None
    if grid[end[0], end[1]] == WALL:
        return False, f"end_point {list(end)} is a wall", None, None, None
    return True, "", grid, start, end


def make_result(path, explored, elapsed, message=""):
    """Build the standard pathfinding result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "found_solution": len(path_list) > 0,
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": max(len(path_list) - 1, 0),
        "search_time": float(elapsed),
        "message": message,
    }


def error_result(message):
    """Build a failed pathfinding result carrying an error message."""
    return make_result([], 0, 0.0, message)


def reconstruct_path(parent, start, end):
    """Rebuild the path from start to end using a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent.get(node)
    path.reverse()
    if not path or path[0] != start:
        return []
    return path


def open_neighbors(grid, node):
    """Yield the 4-connected open (path) neighbours of a node."""
    r, c = node
    rows, cols = grid.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == PATH:
            yield (nr, nc)


def bfs_distances(grid, start):
    """Return an int matrix of BFS step distances from start (-1 = unreachable)."""
    rows, cols = grid.shape
    dist = np.full((rows, cols), -1, dtype=np.int64)
    start = (int(start[0]), int(start[1]))
    dist[start[0], start[1]] = 0
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(grid, node):
            if dist[nb[0], nb[1]] < 0:
                dist[nb[0], nb[1]] = dist[node[0], node[1]] + 1
                queue.append(nb)
    return dist


def label_components(grid):
    """Label connected regions of open cells.

    Returns:
        (labels, count) where labels has -1 for walls and region ids otherwise.
    """
    rows, cols = grid.shape
    labels = np.full((rows, cols), -1, dtype=np.int64)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r, c] == PATH and labels[r, c] < 0:
                labels[r, c] = count
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in open_neighbors(grid, node):
                        if labels[nb[0], nb[1]] < 0:
                            labels[nb[0], nb[1]] = count
                            queue.append(nb)
                count += 1
    return labels, count
