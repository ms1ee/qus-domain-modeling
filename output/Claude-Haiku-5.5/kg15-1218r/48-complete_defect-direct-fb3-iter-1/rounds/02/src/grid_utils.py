"""Shared grid utilities for maze generation, solving and validation.

Coordinates use the [row, column] convention everywhere.
"""

import warnings
from collections import deque

import numpy as np

OPEN_VALUE = 0
WALL_VALUE = 1
MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_point(value, name="point"):
    """Convert a [row, column] list, tuple or array into an (int, int) tuple.

    Raises TypeError when the value is not a pair of integers.
    """
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise TypeError(f"{name} must be a [row, column] list or tuple, got {value!r}")
    coords = []
    for item in value:
        if isinstance(item, (bool, np.bool_)) or not isinstance(item, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(item))
    return (coords[0], coords[1])


def point_to_list(point):
    """Return a [row, column] list of plain ints."""
    return [int(point[0]), int(point[1])]


def in_bounds(shape, point):
    """Return True when ``point`` lies inside a grid of ``shape``."""
    return 0 <= point[0] < shape[0] and 0 <= point[1] < shape[1]


def validate_maze_array(maze_matrix):
    """Validate a maze matrix format and value range, returning a uint8 array.

    Raises:
        ValueError: for None, empty matrices, wrong dimensionality, or
            values outside {0, 1} (invalid value range).
        TypeError: for non-numeric, ragged or unconvertible data.
    """
    if maze_matrix is None:
        raise ValueError("invalid maze format: maze matrix is None; expected a 2-D numeric array")
    if isinstance(maze_matrix, (str, bytes, dict, set)):
        raise TypeError(
            f"invalid maze format: non-numeric data of type {type(maze_matrix).__name__}; "
            "expected a 2-D numeric array")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            arr = np.asarray(maze_matrix)
    except Exception as exc:  # ragged lists, unconvertible objects, etc.
        raise TypeError(
            f"invalid maze format: data is non-numeric or malformed (ragged or unconvertible): {exc}"
        ) from exc
    if arr.size == 0:
        raise ValueError("invalid maze format: maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(
            f"invalid maze format: expected a 2-D matrix, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(
            f"invalid maze format: non-numeric data (dtype {arr.dtype}); "
            "values must be numeric 0 (open) or 1 (wall)")
    if not np.isin(arr, (0, 1)).all():
        bad = np.unique(arr[~np.isin(arr, (0, 1))])
        sample = ", ".join(str(v) for v in bad[:5].tolist())
        raise ValueError(
            f"invalid value range: maze values must be 0 (open) or 1 (wall); found {sample}")
    return arr.astype(np.uint8)


def iter_open_neighbors(maze, point):
    """Yield the 4-connected open neighbours of ``point`` in a fixed order."""
    r, c = point
    rows, cols = maze.shape
    for dr, dc in MOVES:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == OPEN_VALUE:
            yield (nr, nc)


def reachable_cells(maze, start):
    """Return the set of open cells reachable from ``start`` (BFS)."""
    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nb in iter_open_neighbors(maze, current):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def open_component_count(maze):
    """Return the number of 4-connected components made of open cells."""
    rows, cols = maze.shape
    seen = np.zeros(maze.shape, dtype=bool)
    count = 0
    for r, c in zip(*np.nonzero(maze == OPEN_VALUE)):
        r, c = int(r), int(c)
        if seen[r, c]:
            continue
        count += 1
        seen[r, c] = True
        stack = [(r, c)]
        while stack:
            cr, cc = stack.pop()
            for dr, dc in MOVES:
                nr, nc = cr + dr, cc + dc
                if (0 <= nr < rows and 0 <= nc < cols
                        and maze[nr, nc] == OPEN_VALUE and not seen[nr, nc]):
                    seen[nr, nc] = True
                    stack.append((nr, nc))
    return count


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for searching.

    Returns:
        (maze ndarray uint8, start tuple, end tuple)

    Raises TypeError/ValueError with descriptive messages on invalid input.
    """
    maze = validate_maze_array(maze_matrix)
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(maze.shape, point):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {maze.shape}")
        if maze[point] == WALL_VALUE:
            raise ValueError(f"{name} {list(point)} is a wall cell")
    return maze, start, end


def reconstruct_path(parent, start, end):
    """Rebuild a path from start to end using a parent map."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return path


def build_result(found, path, explored, elapsed):
    """Build the standard solver result dictionary."""
    path_list = [point_to_list(p) for p in path]
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(elapsed),
    }


def error_result(message, algorithm=None):
    """Build a failure result dictionary containing an error message."""
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "algorithm": algorithm,
        "start_point": None,
        "end_point": None,
        "error": message,
    }
