"""Shared coordinate, matrix and graph helpers.

Coordinates are always [row, column]; internally they are represented as
tuples of Python ints.
"""

from collections import deque

import numpy as np

from config import MAX_MAZE_DIMENSION, MAZE_VALUES, PATH

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def as_int(value, name):
    """Convert value to a Python int, rejecting bools, floats and strings."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def parse_size(size):
    """Parse an int or (rows, columns) pair into a positive (rows, cols) tuple."""
    if isinstance(size, (int, np.integer)) and not isinstance(size, bool):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list)) and len(size) == 2:
        rows = as_int(size[0], "maze rows")
        cols = as_int(size[1], "maze columns")
    else:
        raise ValueError("size must be an integer or a (rows, columns) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    if rows > MAX_MAZE_DIMENSION or cols > MAX_MAZE_DIMENSION:
        raise ValueError(
            f"maze size ({rows}, {cols}) exceeds the maximum dimension {MAX_MAZE_DIMENSION}"
        )
    return rows, cols


def parse_point(point, name="point"):
    """Parse a [row, column] coordinate into a tuple of ints."""
    if point is None or isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, column] pair")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must have exactly two coordinates, got {len(items)}")
    return (as_int(items[0], f"{name} row"), as_int(items[1], f"{name} column"))


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if point is outside a matrix of the given shape."""
    r, c = point
    if not (0 <= r < shape[0] and 0 <= c < shape[1]):
        raise ValueError(
            f"{name} {list(point)} is out of bounds for maze of shape {tuple(shape)}"
        )


def to_maze_array(maze_matrix):
    """Validate and return a 2-D integer maze array containing only 0 and 1.

    Raises:
        ValueError: for None, empty, non-2D, non-integer or non-0/1 matrices.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        else:
            arr = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got shape {arr.shape}")
    if not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"maze matrix must contain integers, got dtype {arr.dtype}")
    if not np.isin(arr, MAZE_VALUES).all():
        bad = np.unique(arr[~np.isin(arr, MAZE_VALUES)])[:5].tolist()
        raise ValueError(f"maze matrix contains values other than 0 and 1: {bad}")
    return arr


def open_mask(maze):
    """Return a list-of-lists boolean mask where True marks an open path cell."""
    return (np.asarray(maze) == PATH).tolist()


def iter_open_neighbors(mask, node):
    """Yield the 4-connected open neighbours of node (row, col)."""
    r, c = node
    rows = len(mask)
    cols = len(mask[0])
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and mask[nr][nc]:
            yield (nr, nc)


def bfs_distances(mask, start):
    """Return a dict mapping every node reachable from start to its distance."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in iter_open_neighbors(mask, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs for a pathfinding run.

    Returns:
        (maze array, start tuple, end tuple, open mask)

    Raises:
        ValueError: on any invalid input.
    """
    maze = to_maze_array(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_in_bounds(start, maze.shape, "start_point")
    check_in_bounds(end, maze.shape, "end_point")
    mask = open_mask(maze)
    if not mask[start[0]][start[1]]:
        raise ValueError(f"start_point {list(start)} is a wall")
    if not mask[end[0]][end[1]]:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end, mask


def reconstruct_path(parent, end):
    """Rebuild the start -> end path from a parent map (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_result(found, path, explored, elapsed, visit_order):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": [[int(r), int(c)] for r, c in path],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visit_order": [[int(r), int(c)] for r, c in visit_order],
    }
