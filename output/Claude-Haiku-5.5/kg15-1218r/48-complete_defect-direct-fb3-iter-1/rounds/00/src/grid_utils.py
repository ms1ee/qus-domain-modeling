"""Shared grid utilities for maze generation, solving and validation.

Coordinates use the [row, column] convention everywhere.
"""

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
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        ValueError: when the matrix is None, empty, not 2-D, or has values other than 0/1.
        TypeError: when the matrix cannot be converted or contains non-numeric data.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze matrix could not be converted to a numeric array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values only, got dtype {arr.dtype}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix values must be 0 (open) or 1 (wall) only")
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
