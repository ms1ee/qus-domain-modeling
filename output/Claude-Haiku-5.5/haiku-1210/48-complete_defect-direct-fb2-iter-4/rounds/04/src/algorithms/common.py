"""Shared helpers used by maze generators, solvers, validator and utilities.

Coordinates are always ``[row, column]``. Internally they are represented as
tuples of Python ints; public results convert them to lists of ints.
"""

from collections import deque

import numpy as np

from config import PASSAGE, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
LATTICE_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def ensure_int(value, name):
    """Return ``value`` as a Python int or raise TypeError."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def to_point(point, name="coordinate"):
    """Convert a ``[row, column]`` object into a tuple of two ints.

    Raises:
        TypeError: if the value is None, not a sequence, or has non-integer parts.
        ValueError: if the sequence does not contain exactly two items.
    """
    if point is None:
        raise TypeError(f"{name} cannot be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(f"{name} must be a [row, column] pair, got {type(point).__name__}")
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {point!r}")
    row = ensure_int(point[0], f"{name} row")
    col = ensure_int(point[1], f"{name} column")
    return (row, col)


def coerce_maze(maze_matrix):
    """Validate a maze matrix and return a uint8 copy with values 0 and 1.

    Raises:
        TypeError: for None, non-numeric dtypes or unconvertible objects.
        ValueError: for empty matrices, wrong dimensionality or invalid values.
    """
    if maze_matrix is None:
        raise TypeError("maze matrix cannot be None")
    try:
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        else:
            arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.all(np.isin(arr, (0, 1))):
        raise ValueError("maze matrix values must be 0 (passage) or 1 (wall)")
    return arr.astype(np.uint8)


def in_bounds(point, shape):
    """Return True if ``point`` lies inside a matrix of ``shape``."""
    return 0 <= point[0] < shape[0] and 0 <= point[1] < shape[1]


def neighbors4(point, shape):
    """Yield the in-bounds orthogonal neighbours of ``point``."""
    for dr, dc in DIRECTIONS:
        q = (point[0] + dr, point[1] + dc)
        if in_bounds(q, shape):
            yield q


def open_neighbors(maze, point):
    """Return orthogonal neighbours of ``point`` that are passages."""
    return [q for q in neighbors4(point, maze.shape) if maze[q] == PASSAGE]


def lattice_neighbors(point, shape):
    """Yield in-bounds cells two steps away (used by cell-based generators)."""
    for dr, dc in LATTICE_STEPS:
        q = (point[0] + dr, point[1] + dc)
        if in_bounds(q, shape):
            yield q


def bfs_distances(maze, start):
    """Return a dict mapping every passage reachable from ``start`` to its distance."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for nb in neighbors4(cur, maze.shape):
            if maze[nb] == PASSAGE and nb not in dist:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return dist


def is_connected(maze):
    """Return True if all passage cells form a single connected region."""
    cells = np.argwhere(maze == PASSAGE)
    if len(cells) == 0:
        return False
    first = (int(cells[0][0]), int(cells[0][1]))
    return len(bfs_distances(maze, first)) == len(cells)


def manhattan(a, b):
    """Manhattan distance between two grid points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def reconstruct_path(parent, end):
    """Rebuild a path from a parent map; ``parent[start]`` must be None."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def check_point(maze, point, name):
    """Validate that ``point`` is in bounds and is a passage in ``maze``."""
    p = to_point(point, name)
    if not in_bounds(p, maze.shape):
        raise ValueError(f"{name} {list(p)} is out of bounds for maze of shape {maze.shape}")
    if maze[p] != PASSAGE:
        raise ValueError(f"{name} {list(p)} is a wall")
    return p


def check_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze, start and end for pathfinding.

    Returns:
        tuple: (maze as uint8 ndarray, start tuple, end tuple)
    """
    maze = coerce_maze(maze_matrix)
    start = check_point(maze, start_point, "start_point")
    end = check_point(maze, end_point, "end_point")
    return maze, start, end


def normalize_size(size):
    """Convert ``size`` (int or (rows, cols)) into a (rows, cols) tuple of ints.

    Raises:
        TypeError: for unsupported types.
        ValueError: for non-positive dimensions.
    """
    if isinstance(size, (tuple, list, np.ndarray)):
        if len(size) != 2:
            raise ValueError(f"size must contain exactly two values (rows, cols), got {size!r}")
        rows = ensure_int(size[0], "size rows")
        cols = ensure_int(size[1], "size columns")
    else:
        rows = cols = ensure_int(size, "size")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got rows={rows}, cols={cols}")
    return rows, cols


def resolve_generation_start(start_point, shape):
    """Return the generation start point as a tuple, defaulting to (0, 0)."""
    if start_point is None:
        return (0, 0)
    p = to_point(start_point, "start_point")
    if not in_bounds(p, shape):
        raise ValueError(f"start_point {list(p)} is out of bounds for maze of shape {shape}")
    return p


def default_end(start, shape):
    """Return the farthest lattice cell (same parity as start) in the bottom-right direction."""
    def far(s, n):
        last = n - 1
        return last - ((last - s) % 2)

    return (far(start[0], shape[0]), far(start[1], shape[1]))


def coords_to_list(path):
    """Convert a list of tuples into a list of [row, col] lists of ints."""
    return [[int(p[0]), int(p[1])] for p in path]


def make_result(algorithm, found, path, explored, elapsed):
    """Build the standard pathfinding result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": coords_to_list(path),
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": None,
    }


def failure_result(algorithm, message):
    """Build a pathfinding result dictionary describing an error."""
    return {
        "algorithm": str(algorithm),
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "error": str(message),
    }
