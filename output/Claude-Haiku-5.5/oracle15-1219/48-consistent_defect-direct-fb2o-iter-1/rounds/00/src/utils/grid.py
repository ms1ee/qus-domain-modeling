"""Shared grid helpers used by generators, solvers, validators and analyzers."""

from collections import deque

import numpy as np

from config import MIN_MAZE_SIZE, OPEN

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _as_int(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def parse_size(size):
    """Parse a maze size given as an int (square) or a (rows, cols) pair.

    Raises:
        TypeError: if the size has the wrong type.
        ValueError: if the size is negative, zero or too small.
    """
    if isinstance(size, (int, np.integer)) and not isinstance(size, bool):
        rows = cols = _as_int(size, "size")
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        rows = _as_int(size[0], "rows")
        cols = _as_int(size[1], "cols")
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}, got ({rows}, {cols})"
        )
    return rows, cols


def as_maze_array(maze_matrix):
    """Convert input to a validated 2-D numeric numpy array.

    Raises:
        ValueError: for None, empty or non-2-D input.
        TypeError: for non-numeric input.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, (str, bytes)):
        raise TypeError("maze_matrix must be a numeric matrix, got a string")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - report any conversion failure
        raise TypeError(f"maze_matrix cannot be converted to a numeric array: {exc}") from exc
    if arr.dtype == object:
        raise TypeError("maze_matrix contains non-numeric values (object dtype)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze_matrix must be numeric, got dtype {arr.dtype}")
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-D, got {arr.ndim}-D array")
    return arr


def require_binary(arr):
    """Raise ValueError if the array contains values other than 0 and 1."""
    invalid = np.unique(arr[(arr != 0) & (arr != 1)])
    if invalid.size:
        raise ValueError(
            f"maze_matrix contains values other than 0 and 1: {invalid.tolist()[:10]}"
        )


def as_point(point, shape, name):
    """Validate a [row, column] coordinate against a matrix shape.

    Returns:
        [row, column] as a list of Python ints.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise TypeError(f"{name} must be a [row, column] pair")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {point!r}")
    row, col = items
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    row, col = int(row), int(col)
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze shape {tuple(shape)}")
    return [row, col]


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs for a search.

    Returns:
        (open_mask, start_tuple, end_tuple)
    """
    arr = as_maze_array(maze_matrix)
    require_binary(arr)
    start = as_point(start_point, arr.shape, "start_point")
    end = as_point(end_point, arr.shape, "end_point")
    open_mask = arr == OPEN
    if not open_mask[start[0], start[1]]:
        raise ValueError(f"start_point {start} is a wall")
    if not open_mask[end[0], end[1]]:
        raise ValueError(f"end_point {end} is a wall")
    return open_mask, (start[0], start[1]), (end[0], end[1])


def open_neighbors(open_mask, r, c):
    """Yield open 4-neighbours of cell (r, c)."""
    rows, cols = open_mask.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
            yield (nr, nc)


def reconstruct_path(parents, end):
    """Rebuild a start->end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def build_result(found, path, explored, elapsed):
    """Create the standard pathfinding result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def bfs_distances(open_mask, start):
    """Return a dict {(r, c): steps} of all cells reachable from start."""
    s = (int(start[0]), int(start[1]))
    dist = {s: 0}
    queue = deque([s])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(open_mask, node[0], node[1]):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_components(open_mask):
    """Count connected components of open cells."""
    seen = np.zeros(open_mask.shape, dtype=bool)
    count = 0
    for r, c in np.argwhere(open_mask):
        r, c = int(r), int(c)
        if seen[r, c]:
            continue
        count += 1
        seen[r, c] = True
        queue = deque([(r, c)])
        while queue:
            node = queue.popleft()
            for nb in open_neighbors(open_mask, node[0], node[1]):
                if not seen[nb]:
                    seen[nb] = True
                    queue.append(nb)
    return count
