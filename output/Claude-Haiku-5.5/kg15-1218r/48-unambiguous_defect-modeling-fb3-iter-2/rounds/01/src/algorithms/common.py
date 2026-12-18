"""Shared helpers for maze search algorithms and maze validation.

Conventions used throughout the project:
- A maze is a 2D numpy array. 0 marks an open cell (path), 1 marks a wall.
- Coordinates are [row, column] pairs of Python integers.
- Paths are lists of [row, column] lists ordered from start to end.
"""

from collections import deque

import numpy as np

OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
NUMERIC_KINDS = ("b", "i", "u", "f")


def parse_coordinate(value, shape, name):
    """Parse a [row, column] coordinate and check it lies inside shape.

    Returns a tuple ((row, col), None) on success or (None, error_message).
    """
    if value is None:
        return None, f"{name} is required"
    try:
        arr = np.asarray(value)
    except Exception:
        return None, f"{name} must be a [row, column] pair"
    if arr.shape != (2,):
        return None, f"{name} must be a [row, column] pair, got shape {arr.shape}"
    if arr.dtype.kind not in ("i", "u"):
        return None, f"{name} must contain integer coordinates"
    row, col = int(arr[0]), int(arr[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        return None, (
            f"{name} [{row}, {col}] is out of bounds for maze shape "
            f"{tuple(int(s) for s in shape)}"
        )
    return (row, col), None


def check_matrix(maze_matrix):
    """Validate a maze matrix and return a uint8 copy.

    Returns (uint8_array, None) on success or (None, error_message).
    """
    if isinstance(maze_matrix, (list, tuple)):
        try:
            maze_matrix = np.asarray(maze_matrix)
        except Exception as exc:
            return None, f"maze_matrix could not be converted to an array: {exc}"
    if not isinstance(maze_matrix, np.ndarray):
        return None, f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return None, "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return None, f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
    if maze_matrix.dtype.kind not in NUMERIC_KINDS:
        return None, f"maze_matrix contains non-numeric data (dtype {maze_matrix.dtype})"
    invalid = ~np.isin(maze_matrix, [0, 1])
    if invalid.any():
        return None, (
            "maze_matrix must contain only 0 (path) and 1 (wall); "
            f"found {int(invalid.sum())} other value(s)"
        )
    return maze_matrix.astype(np.uint8), None


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns (maze, start, end, error). When error is not None the other
    values are None.
    """
    maze, error = check_matrix(maze_matrix)
    if error is not None:
        return None, None, None, error
    start, error = parse_coordinate(start_point, maze.shape, "start_point")
    if error is not None:
        return None, None, None, error
    end, error = parse_coordinate(end_point, maze.shape, "end_point")
    if error is not None:
        return None, None, None, error
    if maze[start] == 1:
        return None, None, None, f"start_point {list(start)} is a wall cell"
    if maze[end] == 1:
        return None, None, None, f"end_point {list(end)} is a wall cell"
    return maze, start, end, None


def open_neighbors(maze, cell):
    """Yield the 4-connected open (0-valued) neighbours of a cell."""
    row, col = cell
    height, width = maze.shape
    for d_row, d_col in OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and maze[n_row, n_col] == 0:
            yield (n_row, n_col)


def reconstruct_path(parent, start, end):
    """Rebuild the path from start to end using a parent mapping."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return [[int(row), int(col)] for row, col in path]


def make_result(algorithm, path, explored, elapsed, found, visited=None):
    """Build the standard search result dictionary."""
    return {
        "success": True,
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visited_matrix": visited,
        "error_message": None,
    }


def make_error_result(algorithm, message):
    """Build a search result dictionary describing an error."""
    return {
        "success": False,
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "visited_matrix": None,
        "error_message": message,
    }


def bfs_distances(maze, start):
    """Return a dict mapping each cell reachable from start to its distance."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbour in open_neighbors(maze, current):
            if neighbour not in distances:
                distances[neighbour] = distances[current] + 1
                queue.append(neighbour)
    return distances


def count_open_components(maze):
    """Count the connected regions formed by open cells."""
    visited = np.zeros(maze.shape, dtype=bool)
    components = 0
    for row, col in np.argwhere(maze == 0):
        start = (int(row), int(col))
        if visited[start]:
            continue
        components += 1
        visited[start] = True
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbour in open_neighbors(maze, current):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    queue.append(neighbour)
    return components
