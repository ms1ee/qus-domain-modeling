"""Shared helpers for maze generators and solvers.

Coordinates are always [row, column] pairs of Python ints.
"""

import numpy as np

from config import MAX_MAZE_SIZE, PATH, WALL

MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_size(size):
    """Normalise a maze size argument into (rows, cols) of cell counts.

    Accepts a positive int (square maze) or a pair [rows, cols].
    Raises ValueError for invalid input.
    """
    if isinstance(size, bool):
        raise ValueError("maze size must be an integer or a pair of integers, not bool")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and np.ndim(size) == 1 and len(size) == 2:
        values = list(size)
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"maze size values must be integers, got {value!r}")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise ValueError(f"maze size must be an integer or a pair [rows, cols], got {size!r}")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows > MAX_MAZE_SIZE or cols > MAX_MAZE_SIZE:
        raise ValueError(f"maze size must not exceed {MAX_MAZE_SIZE} per dimension, got {rows}x{cols}")
    return rows, cols


def parse_point(point, shape, name="point"):
    """Convert a coordinate into a (row, col) tuple of ints within ``shape``.

    Raises ValueError with a descriptive message on any problem.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict, set)):
        raise ValueError(f"{name} must be a pair of integers [row, column], got {point!r}")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"{name} cannot be interpreted as coordinates: {exc}") from exc
    if arr.shape != (2,):
        raise ValueError(f"{name} must contain exactly two coordinates [row, column], got shape {arr.shape}")
    if arr.dtype.kind not in "iuf":
        raise ValueError(f"{name} must contain numeric coordinates, got dtype {arr.dtype}")
    if arr.dtype.kind == "f" and not np.all(arr == np.floor(arr)):
        raise ValueError(f"{name} must contain integer coordinates, got {arr.tolist()}")
    row, col = int(arr[0]), int(arr[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a grid of shape {tuple(shape)}"
        )
    return row, col


def neighbors(maze, row, col):
    """Yield passable 4-neighbours of (row, col) as (row, col) tuples."""
    rows, cols = maze.shape
    for dr, dc in MOVES:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            yield nr, nc


def reconstruct_path(parent, start, end):
    """Build the path list [[r, c], ...] from start to end using parent links."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def build_result(found, path, explored, elapsed):
    """Create the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def check_endpoints(maze, start_point, end_point):
    """Parse and verify start and end points on an open cell of ``maze``."""
    start = parse_point(start_point, maze.shape, "start_point")
    end = parse_point(end_point, maze.shape, "end_point")
    if maze[start] == WALL:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] == WALL:
        raise ValueError(f"end_point {list(end)} is a wall")
    return start, end
